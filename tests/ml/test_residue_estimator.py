import json
import math
import unittest
from pathlib import Path
from unittest.mock import patch

from backend.services import residue_estimator


class ResidueEstimatorTests(unittest.TestCase):
    def test_estimates_residue_from_tracked_csv_files(self):
        result = residue_estimator.estimate_residue(
            crop_type="Rice",
            state="Punjab",
            district="Ludhiana",
            area_ha=1,
        )

        self.assertGreater(result["estimates"]["generated_residue_t"], 0)
        self.assertGreater(result["inputs"]["yield_t_per_ha"], 0)
        self.assertEqual(result["status"], "gross_estimate_only")

    def test_rejects_unsupported_crop(self):
        with self.assertRaisesRegex(ValueError, "Unsupported crop"):
            residue_estimator.estimate_residue(
                crop_type="Paddy",
                state="Punjab",
                district="Ludhiana",
                area_ha=1,
            )

    def test_rejects_unknown_state_and_district(self):
        for field, value in (("state", "Atlantis"), ("district", "NoSuchDistrict")):
            inputs = {
                "crop_type": "Rice",
                "state": "Punjab",
                "district": "Ludhiana",
                "area_ha": 1,
            }
            inputs[field] = value
            with self.subTest(field=field):
                with self.assertRaisesRegex(ValueError, "No crop yield records"):
                    residue_estimator.estimate_residue(**inputs)

    def test_rejects_invalid_area(self):
        for area in (0, -1, math.nan, math.inf, True, "1"):
            with self.subTest(area=area):
                with self.assertRaises(ValueError):
                    residue_estimator.estimate_residue(
                        crop_type="Rice",
                        state="Punjab",
                        district="Ludhiana",
                        area_ha=area,
                    )

    def test_missing_crop_yield_csv_raises_file_not_found(self):
        with patch.object(Path, "is_file", return_value=False):
            with self.assertRaisesRegex(FileNotFoundError, "Crop yield data not found"):
                residue_estimator.get_crop_yield("Rice", "Punjab", "Ludhiana")

    def test_missing_crop_coefficients_csv_raises_file_not_found(self):
        with patch.object(Path, "is_file", return_value=False):
            with self.assertRaisesRegex(
                FileNotFoundError,
                "Crop coefficients data not found",
            ):
                residue_estimator.get_crop_coefficients("Rice")

    def test_generated_residue_is_not_farmer_confirmed_sale_quantity(self):
        result = residue_estimator.estimate_residue(
            crop_type="Rice",
            state="Punjab",
            district="Ludhiana",
            area_ha=1,
        )

        self.assertGreater(result["estimates"]["generated_residue_t"], 0)
        self.assertIsNone(result["estimates"]["available_for_sale_t"])
        self.assertNotIn("farmer_confirmed_quantity_t", result["estimates"])

    def test_recovery_inputs_must_include_fraction_and_source(self):
        common = {
            "crop_type": "Rice",
            "state": "Punjab",
            "district": "Ludhiana",
            "area_ha": 1,
        }
        with self.assertRaisesRegex(ValueError, "recovery_source requires"):
            residue_estimator.estimate_residue(
                **common,
                recovery_source="synthetic test source",
            )
        with self.assertRaisesRegex(ValueError, "recovery_source is required"):
            residue_estimator.estimate_residue(
                **common,
                recoverable_fraction=0.5,
            )

    def test_recoverable_and_reserved_estimates_are_explicit(self):
        result = residue_estimator.estimate_residue(
            crop_type="Rice",
            state="Punjab",
            district="Ludhiana",
            area_ha=1,
            recoverable_fraction=0.5,
            recovery_source="synthetic test assumption",
            reserved_or_committed_t=1,
        )

        generated = result["estimates"]["generated_residue_t"]
        self.assertAlmostEqual(result["estimates"]["recoverable_residue_t"], generated * 0.5)
        self.assertAlmostEqual(result["estimates"]["available_for_sale_t"], generated * 0.5 - 1)

    def test_response_is_strictly_json_serializable(self):
        result = residue_estimator.estimate_residue(
            crop_type="Rice",
            state="Punjab",
            district="Ludhiana",
            area_ha=1,
        )

        json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
