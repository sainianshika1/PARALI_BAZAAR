"""Train and evaluate the multi-location regional VIIRS fire-risk classifier."""

from __future__ import annotations

import argparse
import json
import math
import platform
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.base import BaseEstimator, ClassifierMixin, TransformerMixin
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import GradientBoostingClassifier, RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    average_precision_score,
    balanced_accuracy_score,
    brier_score_loss,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.tree import DecisionTreeClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.utils.class_weight import compute_sample_weight


RANDOM_SEED = 42
EXPECTED_ROWS = 91_300
EXPECTED_POSITIVES = 22_976
EXPECTED_NEGATIVES = 68_324
EARTH_RADIUS_KM = 6371.0088
BUFFER_RADIUS_KM = 25.0
GEOGRAPHIC_HOLDOUT_FRACTION = 0.20

DATASET_PATH = Path("data") / "fire_risk_training_multi_location.csv"
WEATHER_METADATA_PATH = Path("data") / "raw" / "weather_multi_location_metadata.json"
MODEL_PATH = Path("ml") / "risk_model.pkl"
METADATA_PATH = Path("ml") / "risk_model_metadata.json"
EVALUATION_PATH = Path("ml") / "risk_model_evaluation.csv"
NASA_VIIRS_REFERENCE_URL = (
    "https://www.earthdata.nasa.gov/data/instruments/viirs/"
    "viirs-i-band-375-m-active-fire-data"
)

ORIGINAL_FEATURES = [
    "temperature_max_c",
    "temperature_min_c",
    "rainfall_mm",
    "wind_speed_max_kmh",
    "humidity_mean_pct",
    "latitude",
    "longitude",
    "month",
]
TARGET_COLUMN = "fire_detected"
LEAKAGE_COLUMN = "fire_detection_count"
LOCATION_COLUMNS = ["state", "district"]
DATE_COLUMN = "date"
ENGINEERED_FEATURES = [
    "temperature_mean",
    "temperature_range",
    "is_dry_day",
    "month_sin",
    "month_cos",
]

FEATURE_CONFIGURATIONS = [
    {
        "name": "original_with_geo",
        "engineered": False,
        "include_coordinates": True,
    },
    {
        "name": "original_without_geo",
        "engineered": False,
        "include_coordinates": False,
    },
    {
        "name": "engineered_with_geo",
        "engineered": True,
        "include_coordinates": True,
    },
    {
        "name": "engineered_without_geo",
        "engineered": True,
        "include_coordinates": False,
    },
]


class DatasetValidationError(ValueError):
    """Raised when the training data does not meet the expected contract."""


class LiveFeatureEngineer(TransformerMixin, BaseEstimator):
    """Deterministic, pickleable features built from the original live inputs."""

    def __init__(
        self,
        engineered: bool = False,
        include_coordinates: bool = True,
    ) -> None:
        self.engineered = engineered
        self.include_coordinates = include_coordinates

    def fit(self, X: pd.DataFrame, y: Any = None) -> LiveFeatureEngineer:
        self._as_frame(X)
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        frame = self._as_frame(X)
        result = frame.loc[:, ORIGINAL_FEATURES].apply(
            pd.to_numeric,
            errors="raise",
        ).copy()

        if self.engineered:
            result["temperature_mean"] = (
                result["temperature_max_c"] + result["temperature_min_c"]
            ) / 2.0
            result["temperature_range"] = (
                result["temperature_max_c"] - result["temperature_min_c"]
            )
            result["is_dry_day"] = (result["rainfall_mm"] == 0).astype("int8")
            month_angle = 2.0 * np.pi * result["month"] / 12.0
            result["month_sin"] = np.sin(month_angle)
            result["month_cos"] = np.cos(month_angle)

        selected_columns = self.get_feature_names_out()
        return result.loc[:, selected_columns].astype("float64")

    def get_feature_names_out(
        self,
        input_features: Any = None,
    ) -> np.ndarray:
        columns = list(ORIGINAL_FEATURES)
        if self.engineered:
            columns.extend(ENGINEERED_FEATURES)
        if not self.include_coordinates:
            columns = [
                column
                for column in columns
                if column not in {"latitude", "longitude"}
            ]
        return np.asarray(columns, dtype=object)

    @staticmethod
    def _as_frame(X: Any) -> pd.DataFrame:
        if not isinstance(X, pd.DataFrame):
            raise TypeError(
                "The saved risk pipeline expects a pandas DataFrame with named "
                "original input features."
            )
        missing = [column for column in ORIGINAL_FEATURES if column not in X.columns]
        if missing:
            raise ValueError(f"Missing original input features: {missing}")
        return X


class MonthlyRateBaseline(ClassifierMixin, BaseEstimator):
    """A simple month-only baseline with Laplace-smoothed training rates."""

    def fit(self, X: pd.DataFrame, y: pd.Series) -> MonthlyRateBaseline:
        target = pd.Series(y).astype(int).reset_index(drop=True)
        months = pd.to_numeric(X["month"], errors="raise").reset_index(drop=True)
        frame = pd.DataFrame({"month": months, "target": target})
        totals = frame.groupby("month")["target"].agg(["sum", "count"])
        self.month_rates_ = (
            (totals["sum"] + 1.0) / (totals["count"] + 2.0)
        ).to_dict()
        self.prior_ = float(target.mean())
        self.classes_ = np.asarray([0, 1], dtype=int)
        return self

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        month_values = pd.to_numeric(X["month"], errors="raise")
        positive_probability = (
            month_values.map(self.month_rates_)
            .fillna(self.prior_)
            .to_numpy(dtype=float)
        )
        return np.column_stack((1.0 - positive_probability, positive_probability))

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        return (self.predict_proba(X)[:, 1] >= 0.5).astype(int)


class ThresholdedRiskModel(ClassifierMixin, BaseEstimator):
    """Expose the validation-selected threshold through predict()."""

    def __init__(self, pipeline: Pipeline, threshold: float = 0.5) -> None:
        self.pipeline = pipeline
        self.threshold = threshold

    @property
    def classes_(self) -> np.ndarray:
        return self.pipeline.classes_

    def predict_proba(self, X: pd.DataFrame) -> np.ndarray:
        return self.pipeline.predict_proba(X)

    def predict(self, X: pd.DataFrame) -> np.ndarray:
        probabilities = self.predict_proba(X)
        positive_index = int(np.flatnonzero(self.classes_ == 1)[0])
        return (probabilities[:, positive_index] >= self.threshold).astype(int)


def project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def validate_dataset(path: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    if not path.is_file():
        raise FileNotFoundError(f"Training dataset not found: {path}")
    dataframe = pd.read_csv(path)
    required_columns = (
        ORIGINAL_FEATURES
        + [DATE_COLUMN, TARGET_COLUMN, LEAKAGE_COLUMN]
        + LOCATION_COLUMNS
    )
    missing_columns = [
        column for column in required_columns if column not in dataframe.columns
    ]
    if missing_columns:
        raise DatasetValidationError(
            f"Dataset is missing required columns: {missing_columns}"
        )
    if dataframe.shape[0] != EXPECTED_ROWS:
        raise DatasetValidationError(
            f"Expected {EXPECTED_ROWS:,} rows; found {dataframe.shape[0]:,}."
        )

    missing_values = {
        column: int(count)
        for column, count in dataframe.isna().sum().items()
    }
    if any(missing_values.values()):
        raise DatasetValidationError(
            f"Dataset has missing values: "
            f"{ {key: value for key, value in missing_values.items() if value} }"
        )
    duplicate_count = int(
        dataframe.duplicated(LOCATION_COLUMNS + [DATE_COLUMN]).sum()
    )
    if duplicate_count:
        raise DatasetValidationError(
            f"Dataset contains {duplicate_count} duplicate location-date rows."
        )

    parsed_dates = pd.to_datetime(
        dataframe[DATE_COLUMN],
        format="%Y-%m-%d",
        errors="coerce",
    )
    if parsed_dates.isna().any():
        raise DatasetValidationError("Dataset contains invalid ISO date values.")
    dataframe[DATE_COLUMN] = parsed_dates
    dataframe = dataframe.sort_values(
        [DATE_COLUMN, "state", "district"],
        kind="stable",
    ).reset_index(drop=True)

    target_values = set(pd.to_numeric(dataframe[TARGET_COLUMN]).unique().tolist())
    if not target_values.issubset({0, 1}) or target_values != {0, 1}:
        raise DatasetValidationError(
            f"Target must contain both binary classes 0 and 1; found {target_values}."
        )
    if not dataframe[TARGET_COLUMN].isin([0, 1]).all():
        raise DatasetValidationError("Target values must be binary integers.")
    if not (
        dataframe[TARGET_COLUMN].astype(int)
        == (pd.to_numeric(dataframe[LEAKAGE_COLUMN]) > 0).astype(int)
    ).all():
        raise DatasetValidationError(
            "fire_detected is inconsistent with fire_detection_count."
        )
    if dataframe[LOCATION_COLUMNS].nunique().min() < 1:
        raise DatasetValidationError("State or district values are empty.")

    target_counts = dataframe[TARGET_COLUMN].value_counts().reindex(
        [0, 1],
        fill_value=0,
    )
    actual_target_counts = {
        "negative": int(target_counts.loc[0]),
        "positive": int(target_counts.loc[1]),
    }
    expected_target_counts = {
        "negative": EXPECTED_NEGATIVES,
        "positive": EXPECTED_POSITIVES,
    }
    if actual_target_counts != expected_target_counts:
        raise DatasetValidationError(
            f"Target distribution differs from the verified dataset summary: "
            f"{actual_target_counts}."
        )

    inspection = {
        "shape": [int(dataframe.shape[0]), int(dataframe.shape[1])],
        "columns": list(dataframe.columns),
        "dtypes": {
            column: str(dtype) for column, dtype in dataframe.dtypes.items()
        },
        "missing_values_per_column": missing_values,
        "duplicate_location_date_rows": duplicate_count,
        "locations": int(
            dataframe[LOCATION_COLUMNS].drop_duplicates().shape[0]
        ),
        "states": int(dataframe["state"].nunique()),
        "target_distribution": actual_target_counts,
        "date_range": {
            "start": dataframe[DATE_COLUMN].min().date().isoformat(),
            "end": dataframe[DATE_COLUMN].max().date().isoformat(),
        },
        "fire_detection_count_excluded_from_model_features": True,
    }
    if inspection["locations"] != 50 or inspection["states"] != 14:
        raise DatasetValidationError(
            "Expected 50 locations in 14 states; found "
            f"{inspection['locations']} locations in {inspection['states']} states."
        )
    return dataframe, inspection


def location_key_frame(dataframe: pd.DataFrame) -> pd.Series:
    return dataframe["state"].astype(str) + "\x1f" + dataframe["district"].astype(str)


def haversine_matrix_km(
    coordinates_a: np.ndarray,
    coordinates_b: np.ndarray,
) -> np.ndarray:
    first_latitude = np.radians(coordinates_a[:, 0])[:, None]
    first_longitude = np.radians(coordinates_a[:, 1])[:, None]
    second_latitude = np.radians(coordinates_b[:, 0])[None, :]
    second_longitude = np.radians(coordinates_b[:, 1])[None, :]
    delta_latitude = second_latitude - first_latitude
    delta_longitude = second_longitude - first_longitude
    value = (
        np.sin(delta_latitude / 2.0) ** 2
        + np.cos(first_latitude)
        * np.cos(second_latitude)
        * np.sin(delta_longitude / 2.0) ** 2
    )
    angle = 2.0 * np.arcsin(np.sqrt(np.clip(value, 0.0, 1.0)))
    return EARTH_RADIUS_KM * angle


def make_geographic_groups(
    dataframe: pd.DataFrame,
) -> tuple[dict[str, list[str]], list[dict[str, Any]]]:
    locations = (
        dataframe[["state", "district", "latitude", "longitude"]]
        .drop_duplicates()
        .sort_values(["state", "district"])
        .reset_index(drop=True)
    )
    keys = (
        locations["state"].astype(str)
        + "\x1f"
        + locations["district"].astype(str)
    ).tolist()
    coordinates = locations[["latitude", "longitude"]].to_numpy(dtype=float)
    distances = haversine_matrix_km(coordinates, coordinates)

    parents = list(range(len(locations)))

    def find(item: int) -> int:
        while parents[item] != item:
            parents[item] = parents[parents[item]]
            item = parents[item]
        return item

    def union(first: int, second: int) -> None:
        root_first = find(first)
        root_second = find(second)
        if root_first != root_second:
            parents[root_second] = root_first

    overlaps = []
    for first in range(len(locations)):
        for second in range(first + 1, len(locations)):
            distance = float(distances[first, second])
            if distance <= 2.0 * BUFFER_RADIUS_KM:
                union(first, second)
                overlaps.append(
                    {
                        "state_a": str(locations.iloc[first]["state"]),
                        "district_a": str(locations.iloc[first]["district"]),
                        "state_b": str(locations.iloc[second]["state"]),
                        "district_b": str(locations.iloc[second]["district"]),
                        "center_distance_km": round(distance, 3),
                    }
                )

    component_members: dict[int, list[str]] = {}
    for index, key in enumerate(keys):
        component_members.setdefault(find(index), []).append(key)
    ordered_components = sorted(
        component_members.values(),
        key=lambda members: tuple(members),
    )
    groups = {
        f"geo_group_{index:02d}": members
        for index, members in enumerate(ordered_components, start=1)
    }
    return groups, overlaps


def select_geographic_holdout(
    groups: dict[str, list[str]],
) -> tuple[set[str], list[str]]:
    group_names = sorted(groups)
    holdout_count = max(
        1,
        int(round(len(group_names) * GEOGRAPHIC_HOLDOUT_FRACTION)),
    )
    random_generator = np.random.default_rng(RANDOM_SEED)
    chosen = sorted(
        random_generator.choice(
            group_names,
            size=min(holdout_count, len(group_names)),
            replace=False,
        ).tolist()
    )
    heldout_locations = {
        location_key
        for group_name in chosen
        for location_key in groups[group_name]
    }
    return heldout_locations, chosen


def model_variants() -> list[dict[str, Any]]:
    variants = []
    for c_value in [0.1, 1.0]:
        variants.append(
            {
                "family": "Logistic Regression",
                "variant": f"C={c_value}",
                "kind": "logistic",
                "parameters": {
                    "C": c_value,
                    "class_weight": "balanced",
                    "max_iter": 700,
                    "solver": "lbfgs",
                    "random_state": RANDOM_SEED,
                },
            }
        )
    for depth in [8, 14]:
        variants.append(
            {
                "family": "Decision Tree Classifier",
                "variant": f"max_depth={depth}",
                "kind": "decision_tree",
                "parameters": {
                    "max_depth": depth,
                    "min_samples_leaf": 20,
                    "class_weight": "balanced",
                    "random_state": RANDOM_SEED,
                },
            }
        )
    for depth in [12, 20]:
        variants.append(
            {
                "family": "Random Forest Classifier",
                "variant": f"max_depth={depth}",
                "kind": "random_forest",
                "parameters": {
                    "n_estimators": 100,
                    "max_depth": depth,
                    "min_samples_leaf": 10,
                    "max_features": "sqrt",
                    "class_weight": "balanced_subsample",
                    "n_jobs": -1,
                    "random_state": RANDOM_SEED,
                },
            }
        )
    for learning_rate in [0.05, 0.1]:
        variants.append(
            {
                "family": "Gradient Boosting Classifier",
                "variant": f"learning_rate={learning_rate}",
                "kind": "gradient_boosting",
                "parameters": {
                    "n_estimators": 100,
                    "learning_rate": learning_rate,
                    "max_depth": 2,
                    "min_samples_leaf": 20,
                    "random_state": RANDOM_SEED,
                },
            }
        )
    return variants


def make_estimator(specification: dict[str, Any]) -> Any:
    parameters = specification["parameters"]
    kind = specification["kind"]
    if kind == "logistic":
        logistic_parameters = dict(parameters)
        if "alpha" in LogisticRegression().get_params():
            logistic_parameters["alpha"] = 1.0 / logistic_parameters.pop("C")
        return LogisticRegression(**logistic_parameters)
    if kind == "decision_tree":
        return DecisionTreeClassifier(**parameters)
    if kind == "random_forest":
        return RandomForestClassifier(**parameters)
    if kind == "gradient_boosting":
        return GradientBoostingClassifier(**parameters)
    raise ValueError(f"Unknown model kind: {kind}")


def make_pipeline(
    specification: dict[str, Any],
    configuration: dict[str, Any],
) -> Pipeline:
    scaler: Any = (
        StandardScaler()
        if specification["kind"] == "logistic"
        else "passthrough"
    )
    return Pipeline(
        [
            (
                "feature_engineering",
                LiveFeatureEngineer(
                    engineered=configuration["engineered"],
                    include_coordinates=configuration["include_coordinates"],
                ),
            ),
            ("scaler", scaler),
            ("classifier", make_estimator(specification)),
        ]
    )


def fit_pipeline(
    pipeline: Pipeline,
    specification: dict[str, Any],
    features: pd.DataFrame,
    target: pd.Series,
) -> None:
    fit_parameters: dict[str, Any] = {}
    if specification["kind"] == "gradient_boosting":
        fit_parameters["classifier__sample_weight"] = compute_sample_weight(
            class_weight="balanced",
            y=target,
        )
    pipeline.fit(features, target, **fit_parameters)


def positive_probability(model: Any, features: pd.DataFrame) -> np.ndarray:
    probabilities = model.predict_proba(features)
    classes = model.classes_
    positive_index = int(np.flatnonzero(classes == 1)[0])
    return np.asarray(probabilities[:, positive_index], dtype=float)


def choose_f1_threshold(target: pd.Series, probability: np.ndarray) -> float:
    precision, recall, thresholds = precision_recall_curve(
        target,
        probability,
        pos_label=1,
    )
    if thresholds.size == 0:
        return 0.5
    f1_values = (
        2.0
        * precision[: len(thresholds)]
        * recall[: len(thresholds)]
        / np.maximum(
            precision[: len(thresholds)] + recall[: len(thresholds)],
            1e-12,
        )
    )
    best_f1 = float(np.max(f1_values))
    best_indices = np.flatnonzero(np.isclose(f1_values, best_f1))
    best_index = max(
        best_indices,
        key=lambda index: (
            float(recall[index]),
            float(thresholds[index]),
        ),
    )
    return float(thresholds[best_index])


def classification_metrics(
    target: pd.Series,
    probability: np.ndarray,
    threshold: float,
) -> dict[str, Any]:
    actual = np.asarray(target, dtype=int)
    probability = np.clip(np.asarray(probability, dtype=float), 0.0, 1.0)
    prediction = (probability >= threshold).astype(int)
    matrix = confusion_matrix(actual, prediction, labels=[0, 1])
    roc_auc = (
        float(roc_auc_score(actual, probability))
        if np.unique(actual).size == 2
        else math.nan
    )
    average_precision = (
        float(average_precision_score(actual, probability))
        if np.any(actual == 1)
        else 0.0
    )
    return {
        "accuracy": float(accuracy_score(actual, prediction)),
        "precision": float(
            precision_score(actual, prediction, zero_division=0)
        ),
        "recall": float(recall_score(actual, prediction, zero_division=0)),
        "f1": float(f1_score(actual, prediction, zero_division=0)),
        "balanced_accuracy": float(balanced_accuracy_score(actual, prediction)),
        "roc_auc": roc_auc,
        "average_precision": average_precision,
        "brier_score": float(brier_score_loss(actual, probability)),
        "tn": int(matrix[0, 0]),
        "fp": int(matrix[0, 1]),
        "fn": int(matrix[1, 0]),
        "tp": int(matrix[1, 1]),
        "confusion_matrix": matrix.tolist(),
        "support": int(len(actual)),
    }


def build_comparison_row(
    *,
    family: str,
    variant: str,
    configuration_name: str,
    feature_names: list[str],
    hyperparameters: dict[str, Any],
    fit_seconds: float,
    threshold: float,
    threshold_method: str,
    train_metrics: dict[str, Any],
    validation_metrics: dict[str, Any],
    validation_default_metrics: dict[str, Any],
) -> dict[str, Any]:
    row: dict[str, Any] = {
        "run_type": "model_selection_candidate",
        "model_name": family,
        "model_variant": variant,
        "feature_configuration": configuration_name,
        "feature_order": json.dumps(feature_names),
        "hyperparameters": json.dumps(hyperparameters, sort_keys=True),
        "training_seconds": round(fit_seconds, 4),
        "selected_threshold": threshold,
        "threshold_selection_method": threshold_method,
        "train_period": "2021-2023; non-held-out location groups",
        "evaluated_period": "2024; non-held-out location groups",
    }
    for name, value in train_metrics.items():
        row[f"train_{name}"] = value
    for name, value in validation_metrics.items():
        row[f"validation_{name}"] = value
    row["validation_default_threshold_f1"] = validation_default_metrics["f1"]
    row["validation_default_threshold_recall"] = validation_default_metrics["recall"]
    return row


def run_candidate_search(
    train_frame: pd.DataFrame,
    validation_frame: pd.DataFrame,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    X_train = train_frame[ORIGINAL_FEATURES]
    y_train = train_frame[TARGET_COLUMN].astype(int)
    X_validation = validation_frame[ORIGINAL_FEATURES]
    y_validation = validation_frame[TARGET_COLUMN].astype(int)
    candidate_rows: list[dict[str, Any]] = []
    best_candidate: dict[str, Any] | None = None
    best_score: tuple[float, float, float, float] | None = None

    candidates: list[tuple[dict[str, Any], dict[str, Any] | None]] = []
    candidates.append(
        (
            {
                "family": "Majority-class baseline",
                "variant": "most_frequent",
                "kind": "majority",
                "parameters": {"strategy": "prior", "threshold": 0.5},
            },
            None,
        )
    )
    candidates.append(
        (
            {
                "family": "Seasonal/monthly baseline",
                "variant": "Laplace-smoothed monthly rates",
                "kind": "monthly",
                "parameters": {"positive_rate_smoothing": "Laplace (1, 1)"},
            },
            None,
        )
    )
    for configuration in FEATURE_CONFIGURATIONS:
        for specification in model_variants():
            candidates.append((specification, configuration))

    for specification, configuration in candidates:
        configuration_name = (
            configuration["name"] if configuration is not None else "baseline"
        )
        pipeline_started = time.perf_counter()
        if specification["kind"] == "majority":
            model: Any = DummyClassifier(strategy="prior")
            model.fit(X_train, y_train)
            feature_names = []
        elif specification["kind"] == "monthly":
            model = MonthlyRateBaseline()
            model.fit(X_train, y_train)
            feature_names = ["month"]
        else:
            model = make_pipeline(specification, configuration)
            fit_pipeline(model, specification, X_train, y_train)
            feature_names = model.named_steps[
                "feature_engineering"
            ].get_feature_names_out().tolist()
        fit_seconds = time.perf_counter() - pipeline_started

        train_probability = positive_probability(model, X_train)
        validation_probability = positive_probability(model, X_validation)
        if specification["kind"] == "majority":
            threshold = 0.5
            threshold_method = "Fixed majority-class baseline threshold"
        else:
            threshold = choose_f1_threshold(y_validation, validation_probability)
            threshold_method = (
                "2024 selection validation: maximize F1; ties favor recall, "
                "then the higher threshold"
            )
        train_metrics = classification_metrics(
            y_train,
            train_probability,
            threshold,
        )
        validation_metrics = classification_metrics(
            y_validation,
            validation_probability,
            threshold,
        )
        validation_default_metrics = classification_metrics(
            y_validation,
            validation_probability,
            0.5,
        )
        row = build_comparison_row(
            family=specification["family"],
            variant=specification["variant"],
            configuration_name=configuration_name,
            feature_names=feature_names,
            hyperparameters=specification["parameters"],
            fit_seconds=fit_seconds,
            threshold=threshold,
            threshold_method=threshold_method,
            train_metrics=train_metrics,
            validation_metrics=validation_metrics,
            validation_default_metrics=validation_default_metrics,
        )
        candidate_rows.append(row)

        if configuration is None:
            continue
        ranking_score = (
            validation_metrics["f1"],
            validation_metrics["recall"],
            validation_metrics["average_precision"],
            -validation_metrics["brier_score"],
        )
        if best_score is None or ranking_score > best_score:
            best_score = ranking_score
            best_candidate = {
                "specification": specification,
                "configuration": configuration,
                "threshold": threshold,
                "selection_validation_metrics": validation_metrics,
                "selection_training_metrics": train_metrics,
                "selection_validation_default_metrics": validation_default_metrics,
                "training_seconds": fit_seconds,
            }

    if best_candidate is None:
        raise DatasetValidationError("No trainable model candidates were evaluated.")
    return candidate_rows, best_candidate


def fit_selected_model(
    specification: dict[str, Any],
    configuration: dict[str, Any],
    threshold: float,
    training_frame: pd.DataFrame,
) -> tuple[ThresholdedRiskModel, float, dict[str, Any]]:
    pipeline = make_pipeline(specification, configuration)
    X_train = training_frame[ORIGINAL_FEATURES]
    y_train = training_frame[TARGET_COLUMN].astype(int)
    started = time.perf_counter()
    fit_pipeline(pipeline, specification, X_train, y_train)
    elapsed = time.perf_counter() - started
    return ThresholdedRiskModel(pipeline, threshold), elapsed, {
        "train_features": X_train,
        "train_target": y_train,
    }


def append_evaluation_row(
    rows: list[dict[str, Any]],
    *,
    run_type: str,
    model_name: str,
    model_variant: str,
    configuration_name: str,
    feature_order: list[str],
    train_period: str,
    evaluated_period: str,
    training_seconds: float,
    threshold: float,
    target: pd.Series,
    probability: np.ndarray,
) -> dict[str, Any]:
    metrics = classification_metrics(target, probability, threshold)
    row = {
        "run_type": run_type,
        "model_name": model_name,
        "model_variant": model_variant,
        "feature_configuration": configuration_name,
        "feature_order": json.dumps(feature_order),
        "hyperparameters": "",
        "training_seconds": round(training_seconds, 4),
        "selected_threshold": threshold,
        "threshold_selection_method": (
            "Fixed from model-selection 2024 validation; not retuned on this split"
        ),
        "train_period": train_period,
        "evaluated_period": evaluated_period,
    }
    for name, value in metrics.items():
        row[name] = value
    rows.append(row)
    return metrics


def run_saved_model_smoke_test(
    root: Path,
    model_path: Path,
    sample: pd.DataFrame,
) -> dict[str, Any]:
    sample_payload = json.dumps(sample.iloc[0].to_dict(), default=str)
    script = (
        "import json, sys, joblib, pandas as pd\n"
        "model = joblib.load(sys.argv[1])\n"
        "sample = pd.DataFrame([json.loads(sys.argv[2])])\n"
        "prediction = model.predict(sample).tolist()\n"
        "probabilities = model.predict_proba(sample).tolist()\n"
        "assert len(prediction) == 1 and prediction[0] in (0, 1)\n"
        "assert len(probabilities) == 1 and len(probabilities[0]) == 2\n"
        "assert all(0.0 <= value <= 1.0 for value in probabilities[0])\n"
        "assert abs(sum(probabilities[0]) - 1.0) < 1e-8\n"
        "print(json.dumps({'prediction': prediction[0], "
        "'probabilities': probabilities[0]}))\n"
    )
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            script,
            str(model_path),
            sample_payload,
        ],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return json.loads(completed.stdout.strip())


def best_by_group(
    rows: list[dict[str, Any]],
    group_column: str,
) -> list[dict[str, Any]]:
    learned_rows = [
        row
        for row in rows
        if row["run_type"] == "model_selection_candidate"
        and row["model_name"]
        not in {
            "Majority-class baseline",
            "Seasonal/monthly baseline",
        }
    ]
    best: dict[str, dict[str, Any]] = {}
    for row in learned_rows:
        group_value = str(row[group_column])
        current = best.get(group_value)
        ranking = (
            float(row["validation_f1"]),
            float(row["validation_recall"]),
            float(row["validation_average_precision"]),
            -float(row["validation_brier_score"]),
        )
        if current is None:
            best[group_value] = row
            continue
        current_ranking = (
            float(current["validation_f1"]),
            float(current["validation_recall"]),
            float(current["validation_average_precision"]),
            -float(current["validation_brier_score"]),
        )
        if ranking > current_ranking:
            best[group_value] = row
    return [
        {
            group_column: key,
            "model_name": row["model_name"],
            "model_variant": row["model_variant"],
            "feature_configuration": row["feature_configuration"],
            "validation_f1": float(row["validation_f1"]),
            "validation_recall": float(row["validation_recall"]),
            "validation_average_precision": float(
                row["validation_average_precision"]
            ),
            "validation_brier_score": float(row["validation_brier_score"]),
        }
        for key, row in sorted(best.items())
    ]


def best_candidate_for_configuration(
    rows: list[dict[str, Any]],
    configuration_name: str,
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    candidates = [
        row
        for row in rows
        if row["run_type"] == "model_selection_candidate"
        and row["feature_configuration"] == configuration_name
    ]
    if not candidates:
        raise DatasetValidationError(
            f"No model-selection candidates for {configuration_name}."
        )
    best_row = max(
        candidates,
        key=lambda row: (
            float(row["validation_f1"]),
            float(row["validation_recall"]),
            float(row["validation_average_precision"]),
            -float(row["validation_brier_score"]),
        ),
    )
    specification = next(
        (
            variant
            for variant in model_variants()
            if variant["family"] == best_row["model_name"]
            and variant["variant"] == best_row["model_variant"]
        ),
        None,
    )
    configuration = next(
        (
            item
            for item in FEATURE_CONFIGURATIONS
            if item["name"] == configuration_name
        ),
        None,
    )
    if specification is None or configuration is None:
        raise DatasetValidationError(
            f"Could not resolve candidate for {configuration_name}."
        )
    return best_row, specification, configuration


def json_safe(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(key): json_safe(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [json_safe(item) for item in value]
    if isinstance(value, np.ndarray):
        return json_safe(value.tolist())
    if isinstance(value, (np.integer,)):
        return int(value)
    if isinstance(value, (np.floating,)):
        return float(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, (str, int, float, bool)) or value is None:
        return value
    return str(value)


def prepare_and_train() -> int:
    root = project_root()
    dataset_path = root / DATASET_PATH
    model_path = root / MODEL_PATH
    metadata_path = root / METADATA_PATH
    evaluation_path = root / EVALUATION_PATH

    dataframe, inspection = validate_dataset(dataset_path)
    dataframe["location_key"] = location_key_frame(dataframe)
    dataframe["year"] = dataframe[DATE_COLUMN].dt.year

    groups, overlap_pairs = make_geographic_groups(dataframe)
    heldout_locations, heldout_group_names = select_geographic_holdout(groups)
    is_heldout_location = dataframe["location_key"].isin(heldout_locations)
    train_period_mask = dataframe["year"].between(2021, 2023)
    validation_period_mask = dataframe["year"].eq(2024)

    selection_train = dataframe.loc[
        train_period_mask & ~is_heldout_location
    ].copy()
    selection_validation = dataframe.loc[
        validation_period_mask & ~is_heldout_location
    ].copy()
    if selection_train.empty or selection_validation.empty:
        raise DatasetValidationError(
            "Geographic holdout left no chronological training or validation rows."
        )
    if selection_train[TARGET_COLUMN].nunique() != 2:
        raise DatasetValidationError(
            "Model-selection training rows must contain both target classes."
        )
    if selection_validation[TARGET_COLUMN].nunique() != 2:
        raise DatasetValidationError(
            "Model-selection validation rows must contain both target classes."
        )

    evaluation_rows, selected = run_candidate_search(
        selection_train,
        selection_validation,
    )
    specification = selected["specification"]
    configuration = selected["configuration"]
    threshold = float(selected["threshold"])
    configuration_name = configuration["name"]
    feature_names = LiveFeatureEngineer(
        engineered=configuration["engineered"],
        include_coordinates=configuration["include_coordinates"],
    ).get_feature_names_out().tolist()

    # The 2025 test rows are not selected or evaluated until after model selection.
    final_training = dataframe.loc[train_period_mask].copy()
    final_model, final_fit_seconds, fit_data = fit_selected_model(
        specification,
        configuration,
        threshold,
        final_training,
    )
    train_probability = positive_probability(
        final_model,
        fit_data["train_features"],
    )
    final_training_metrics = classification_metrics(
        fit_data["train_target"],
        train_probability,
        threshold,
    )

    full_validation = dataframe.loc[validation_period_mask].copy()
    full_validation_probability = positive_probability(
        final_model,
        full_validation[ORIGINAL_FEATURES],
    )
    final_validation_metrics = append_evaluation_row(
        evaluation_rows,
        run_type="selected_model_full_2024_validation",
        model_name=specification["family"],
        model_variant=specification["variant"],
        configuration_name=configuration_name,
        feature_order=feature_names,
        train_period="2021-2023; all 50 locations",
        evaluated_period="2024; all 50 locations",
        training_seconds=final_fit_seconds,
        threshold=threshold,
        target=full_validation[TARGET_COLUMN].astype(int),
        probability=full_validation_probability,
    )

    test_frame = dataframe.loc[dataframe["year"].eq(2025)].copy()
    test_probability = positive_probability(
        final_model,
        test_frame[ORIGINAL_FEATURES],
    )
    final_test_metrics = append_evaluation_row(
        evaluation_rows,
        run_type="selected_model_untouched_2025_test",
        model_name=specification["family"],
        model_variant=specification["variant"],
        configuration_name=configuration_name,
        feature_order=feature_names,
        train_period="2021-2023; all 50 locations",
        evaluated_period="2025; all 50 locations",
        training_seconds=final_fit_seconds,
        threshold=threshold,
        target=test_frame[TARGET_COLUMN].astype(int),
        probability=test_probability,
    )

    spatial_training = dataframe.loc[
        train_period_mask & ~is_heldout_location
    ].copy()
    spatial_model, spatial_fit_seconds, _ = fit_selected_model(
        specification,
        configuration,
        threshold,
        spatial_training,
    )
    spatial_evaluations = {}
    for year in [2024, 2025]:
        heldout_frame = dataframe.loc[
            dataframe["year"].eq(year) & is_heldout_location
        ].copy()
        if heldout_frame.empty:
            spatial_evaluations[str(year)] = {
                "metrics": None,
                "rows": 0,
                "note": "No held-out location rows for this year.",
            }
            continue
        heldout_probability = positive_probability(
            spatial_model,
            heldout_frame[ORIGINAL_FEATURES],
        )
        run_type = (
            "spatial_holdout_2024_validation"
            if year == 2024
            else "spatial_holdout_2025_test"
        )
        metrics = append_evaluation_row(
            evaluation_rows,
            run_type=run_type,
            model_name=specification["family"],
            model_variant=specification["variant"],
            configuration_name=configuration_name,
            feature_order=feature_names,
            train_period="2021-2023; non-held-out location groups only",
            evaluated_period=f"{year}; held-out location groups only",
            training_seconds=spatial_fit_seconds,
            threshold=threshold,
            target=heldout_frame[TARGET_COLUMN].astype(int),
            probability=heldout_probability,
        )
        spatial_evaluations[str(year)] = {
            "metrics": metrics,
            "rows": int(len(heldout_frame)),
            "locations": int(
                heldout_frame[LOCATION_COLUMNS].drop_duplicates().shape[0]
            ),
        }

    spatial_feature_comparisons = {}
    heldout_validation = dataframe.loc[
        dataframe["year"].eq(2024) & is_heldout_location
    ].copy()
    if heldout_validation.empty:
        raise DatasetValidationError(
            "The geographical holdout has no 2024 rows for feature comparison."
        )
    for configuration_candidate in FEATURE_CONFIGURATIONS:
        candidate_row, candidate_specification, candidate_configuration = (
            best_candidate_for_configuration(
                evaluation_rows,
                configuration_candidate["name"],
            )
        )
        if candidate_configuration["name"] == configuration_name:
            candidate_spatial_model = spatial_model
            candidate_spatial_fit_seconds = spatial_fit_seconds
        else:
            (
                candidate_spatial_model,
                candidate_spatial_fit_seconds,
                _,
            ) = fit_selected_model(
                candidate_specification,
                candidate_configuration,
                float(candidate_row["selected_threshold"]),
                spatial_training,
            )
        candidate_probability = positive_probability(
            candidate_spatial_model,
            heldout_validation[ORIGINAL_FEATURES],
        )
        candidate_threshold = float(candidate_row["selected_threshold"])
        candidate_metrics = append_evaluation_row(
            evaluation_rows,
            run_type="spatial_holdout_2024_feature_configuration",
            model_name=candidate_specification["family"],
            model_variant=candidate_specification["variant"],
            configuration_name=candidate_configuration["name"],
            feature_order=LiveFeatureEngineer(
                engineered=candidate_configuration["engineered"],
                include_coordinates=candidate_configuration[
                    "include_coordinates"
                ],
            ).get_feature_names_out().tolist(),
            train_period="2021-2023; non-held-out location groups only",
            evaluated_period="2024; held-out location groups only",
            training_seconds=candidate_spatial_fit_seconds,
            threshold=candidate_threshold,
            target=heldout_validation[TARGET_COLUMN].astype(int),
            probability=candidate_probability,
        )
        spatial_feature_comparisons[candidate_configuration["name"]] = {
            "model_name": candidate_specification["family"],
            "model_variant": candidate_specification["variant"],
            "validation_f1_on_non_heldout_locations": float(
                candidate_row["validation_f1"]
            ),
            "threshold_selected_on_non_heldout_validation": candidate_threshold,
            "heldout_2024_metrics": candidate_metrics,
            "heldout_2024_rows": int(len(heldout_validation)),
            "heldout_2024_locations": int(
                heldout_validation[LOCATION_COLUMNS]
                .drop_duplicates()
                .shape[0]
            ),
        }

    model_path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(final_model, model_path)
    sample_input = test_frame[ORIGINAL_FEATURES].iloc[[0]].copy()
    smoke_test_result = run_saved_model_smoke_test(
        root,
        model_path,
        sample_input,
    )

    comparison_frame = pd.DataFrame(evaluation_rows)
    comparison_frame.to_csv(evaluation_path, index=False)
    validation_summary_by_feature = best_by_group(
        evaluation_rows,
        "feature_configuration",
    )
    validation_summary_by_model = best_by_group(
        evaluation_rows,
        "model_name",
    )

    try:
        weather_metadata = json.loads(
            (root / WEATHER_METADATA_PATH).read_text(encoding="utf-8")
        )
        weather_source = weather_metadata["collection"]
        weather_model = weather_source.get("model")
    except (OSError, json.JSONDecodeError, KeyError, TypeError):
        weather_source = None
        weather_model = None

    required_input_metadata = [
        {
            "name": "temperature_max_c",
            "dtype": "number",
            "unit": "degrees Celsius",
        },
        {
            "name": "temperature_min_c",
            "dtype": "number",
            "unit": "degrees Celsius",
        },
        {"name": "rainfall_mm", "dtype": "number", "unit": "millimetres per day"},
        {
            "name": "wind_speed_max_kmh",
            "dtype": "number",
            "unit": "kilometres per hour",
        },
        {
            "name": "humidity_mean_pct",
            "dtype": "number",
            "unit": "percent",
        },
        {"name": "latitude", "dtype": "number", "unit": "decimal degrees north"},
        {"name": "longitude", "dtype": "number", "unit": "decimal degrees east"},
        {"name": "month", "dtype": "integer", "unit": "calendar month, 1-12"},
    ]
    engineered_feature_definitions = {
        "temperature_mean": (
            "(temperature_max_c + temperature_min_c) / 2; degrees Celsius"
        ),
        "temperature_range": (
            "temperature_max_c - temperature_min_c; degrees Celsius"
        ),
        "is_dry_day": "1 when rainfall_mm == 0, otherwise 0",
        "month_sin": "sin(2 * pi * month / 12); unitless",
        "month_cos": "cos(2 * pi * month / 12); unitless",
    }
    holdout_names = [
        {
            "state": key.split("\x1f", 1)[0],
            "district": key.split("\x1f", 1)[1],
        }
        for key in sorted(heldout_locations)
    ]
    class_distribution_by_year = (
        dataframe.assign(year=dataframe["year"])
        .groupby(["year", TARGET_COLUMN])
        .size()
        .unstack(fill_value=0)
        .reindex(columns=[0, 1], fill_value=0)
    )
    metadata = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "acquisition_time_convention": {
            "field": "acq_time",
            "format": "HHMM UTC",
            "conversion": (
                "Combine acq_date and acq_time in UTC, convert to Asia/Kolkata, "
                "then use the local calendar date."
            ),
            "official_reference": NASA_VIIRS_REFERENCE_URL,
            "verification": (
                "The current NASA Earthdata VIIRS I-Band 375 m Active Fire Data "
                "attribute table describes Acquisition Time as satellite "
                "acquisition/overpass time in UTC."
            ),
        },
        "selected_model_name": specification["family"],
        "selected_model_variant": specification["variant"],
        "selected_hyperparameters": specification["parameters"],
        "selected_feature_configuration": configuration_name,
        "required_original_input_features": required_input_metadata,
        "selected_model_feature_order": feature_names,
        "engineered_feature_definitions": (
            engineered_feature_definitions
            if configuration["engineered"]
            else {}
        ),
        "coordinates_used_as_model_features": configuration[
            "include_coordinates"
        ],
        "excluded_from_model_inputs": [
            LEAKAGE_COLUMN,
            "state",
            "district",
            DATE_COLUMN,
            TARGET_COLUMN,
        ],
        "target": {
            "column": TARGET_COLUMN,
            "classes": {
                "0": "No matching regional VIIRS active-fire detection",
                "1": "One or more matching regional VIIRS active-fire detections",
            },
            "positive_definition": f"{LEAKAGE_COLUMN} > 0",
        },
        "threshold": {
            "value": threshold,
            "selection": (
                "Maximize F1 on the 2024 chronological validation rows from "
                "non-held-out location groups; ties favor recall, then higher "
                "threshold."
            ),
            "probability_calibration": (
                "No post-fit calibration was applied; Brier score is reported."
            ),
        },
        "split_periods": {
            "training": "2021-2023",
            "model_selection_validation": "2024, non-held-out location groups",
            "full_chronological_validation_report": "2024, all locations",
            "final_chronological_test": "2025, all locations",
        },
        "dataset": {
            "path": str(DATASET_PATH),
            "inspection": inspection,
            "class_distribution_by_year": {
                str(year): {
                    "negative": int(row.loc[0]),
                    "positive": int(row.loc[1]),
                }
                for year, row in class_distribution_by_year.iterrows()
            },
            "source_files": [
                f"data/raw/viirs-snpp_{year}_India.csv"
                for year in range(2021, 2026)
            ],
            "weather_model": weather_model,
            "weather_collection_metadata": (
                str(WEATHER_METADATA_PATH)
                if weather_source is not None
                else None
            ),
            "unresolved_provenance_issues": [
                (
                    "The local VIIRS CSV metadata does not record the original "
                    "download URL/query, extraction date, or source archive "
                    "checksum. NASA FIRMS field definitions are verified, but "
                    "the exact provenance of these local exports remains unknown."
                )
            ],
        },
        "model_selection": {
            "ranking": (
                "Validation F1, then validation recall, average precision, "
                "and lower Brier score."
            ),
            "best_by_feature_configuration": validation_summary_by_feature,
            "best_by_model_family": validation_summary_by_model,
            "selected_candidate_training_metrics": (
                selected["selection_training_metrics"]
            ),
            "selected_candidate_validation_metrics": (
                selected["selection_validation_metrics"]
            ),
            "selected_candidate_default_threshold_validation_metrics": (
                selected["selection_validation_default_metrics"]
            ),
            "candidate_fit_seconds": selected["training_seconds"],
        },
        "final_evaluation": {
            "final_model_training_metrics": final_training_metrics,
            "full_2024_validation_metrics": final_validation_metrics,
            "untouched_2025_test_metrics": final_test_metrics,
            "geographical_generalization": {
                "method": (
                    "Locations whose 25 km buffers overlap are grouped by "
                    "connected components. A seeded 20% of these groups are "
                    "excluded from candidate training and validation. A separate "
                    "model with the selected configuration is fit only on "
                    "2021-2023 non-held-out locations."
                ),
                "heldout_group_names": heldout_group_names,
                "heldout_locations": holdout_names,
                "overlap_group_count": len(groups),
                "overlapping_buffer_pairs": overlap_pairs,
                "spatial_model_training_rows": int(len(spatial_training)),
                "spatial_model_fit_seconds": spatial_fit_seconds,
                "results": spatial_evaluations,
                "validation_by_feature_configuration": (
                    spatial_feature_comparisons
                ),
            },
        },
        "artifacts": {
            "model": str(MODEL_PATH),
            "evaluation_csv": str(EVALUATION_PATH),
            "metadata_json": str(METADATA_PATH),
        },
        "separate_process_smoke_test": smoke_test_result,
        "software_versions": {
            "python": platform.python_version(),
            "pandas": pd.__version__,
            "numpy": np.__version__,
            "scikit_learn": sklearn.__version__,
            "joblib": joblib.__version__,
        },
        "minimum_runtime_versions": {
            "python": ">=3.10",
            "numpy": ">=1.26",
            "pandas": ">=2.0",
            "scikit_learn": ">=1.4",
            "joblib": ">=1.3",
        },
        "scientific_limitations": [
            (
                "The target is regional satellite-detected active-fire occurrence, "
                "not verified crop-residue fire."
            ),
            "No satellite detection does not guarantee that no fire occurred.",
            "The 25 km matching radius is a prototype assumption.",
            "Nearby location buffers can overlap and share detections.",
            (
                "ERA5 historical weather estimates can differ from live "
                "Open-Meteo forecast weather."
            ),
            (
                "The model does not estimate whether an individual farmer's crop "
                "residue will accidentally ignite."
            ),
            (
                "Coverage of 50 representative locations does not establish "
                "nationwide predictive reliability."
            ),
        ],
    }
    metadata = json_safe(metadata)
    metadata_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    print(
        json.dumps(
            {
                "dataset_inspection": inspection,
                "selected_model": specification["family"],
                "selected_variant": specification["variant"],
                "feature_configuration": configuration_name,
                "selected_threshold": threshold,
                "full_2024_validation": final_validation_metrics,
                "untouched_2025_test": final_test_metrics,
                "geographical_generalization": spatial_evaluations,
                "separate_process_smoke_test": smoke_test_result,
                "model_path": str(model_path),
                "evaluation_path": str(evaluation_path),
                "metadata_path": str(metadata_path),
            },
            indent=2,
            default=str,
        )
    )
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    args = parser.parse_args()
    del args
    try:
        return prepare_and_train()
    except (DatasetValidationError, FileNotFoundError, pd.errors.ParserError) as error:
        parser.exit(1, f"Training pipeline failed: {error}\n")


if __name__ == "__main__":
    # Keep custom sklearn steps importable when run as ``python -m ml.train``.
    sys.modules.setdefault("ml.train", sys.modules[__name__])
    LiveFeatureEngineer.__module__ = "ml.train"
    ThresholdedRiskModel.__module__ = "ml.train"
    raise SystemExit(main())