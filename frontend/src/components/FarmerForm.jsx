import { t } from "../locale";
import { useEffect, useId, useState } from "react";
import { Camera } from "lucide-react";
import { api, demo, number } from "../api";
import QualityCard from "./QualityCard";
import RiskCard from "./RiskCard";

const ACRES_TO_HECTARES = 0.40468564224;

export const crops = [
  ["Rice", "Paddy"],
  ["Wheat", "Wheat"],
  ["Maize", "Maize"],
  ["Barley", "Barley"],
];

export const storageConditions = [
  "Dry and covered",
  "Partially covered",
  "Open field",
];

export function cropLabel(value) {
  const match = crops.find(([apiValue]) => apiValue === value);
  return t(match ? match[1] : value);
}

export function CropField() {
  const labelId = useId();
  return (
    <label>
      <span id={labelId}>{t("Crop")}</span>
      <select
        aria-labelledby={labelId}
        name="crop_type"
        required
        defaultValue=""
      >
        <option value="" disabled>
          {t("Choose a crop")}
        </option>
        {crops.map(([value, label]) => (
          <option key={value} value={value}>
            {t(label)}
          </option>
        ))}
      </select>
    </label>
  );
}

export function ProfileForm({ role, initialPhone = "", onSave }) {
  const farmer = role === "farmer";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const fields = Object.fromEntries(new FormData(event.currentTarget));
      await (farmer ? api.registerFarmer : api.registerOwner)(fields);
      onSave();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="panel form" onSubmit={submit}>
      <h2>
        {farmer ? t("Register as a farmer") : t("Register your business")}
      </h2>
      <fieldset disabled={busy} className="form-grid">
        <label>
          {farmer ? t("Full name") : t("Business name")}
          <input
            name={farmer ? "name" : "industry_name"}
            required
            maxLength={100}
          />
        </label>
        <label>
          {t("Phone number")}
          <input
            name="contact"
            type="tel"
            inputMode="numeric"
            placeholder={t("10-digit mobile number")}
            defaultValue={initialPhone}
            required
            maxLength={25}
          />
        </label>
        {!farmer && (
          <label className="full">
            {t("Industry type")}
            <input name="industry_type" type="text" required maxLength={100} />
          </label>
        )}
        <label className="full">
          {t("Village or locality")}
          <input
            name="location"
            placeholder={t("Village, town, or address")}
            required
            maxLength={150}
          />
        </label>
        <label>
          {t("District")}
          <input
            name="district"
            placeholder={t("e.g. Ludhiana")}
            required
            maxLength={100}
          />
        </label>
        <label>
          {t("State")}
          <input
            name="state"
            placeholder={t("e.g. Punjab")}
            required
            maxLength={100}
          />
        </label>
      </fieldset>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button className="button primary" disabled={busy}>
        {busy ? t("Saving…") : t("Create profile")}
      </button>
    </form>
  );
}

function parseCoordinate(value, min, max, label) {
  const trimmed = String(value ?? "").trim();
  if (!trimmed) return null;
  const num = Number(trimmed);
  if (!Number.isFinite(num) || num < min || num > max) {
    throw new Error(label);
  }
  return num;
}

export default function FarmerForm({ farmerId, profile, onSave }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [reports, setReports] = useState({});
  const [latInput, setLatInput] = useState("");
  const [lonInput, setLonInput] = useState("");
  const [placeQuery, setPlaceQuery] = useState("");
  const [searchingPlace, setSearchingPlace] = useState(false);
  const [locStatus, setLocStatus] = useState("");
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  async function searchFarmLocation() {
    const query = placeQuery.trim();
    if (!query) {
      setLocStatus(t("Enter a village, city, or district name to search."));
      return;
    }
    setSearchingPlace(true);
    setLocStatus(t("Finding coordinates…"));
    try {
      const res = await fetch(
        "https://nominatim.openstreetmap.org/search?format=json&limit=1&q=" +
          encodeURIComponent(query),
      );
      const results = res.ok ? await res.json() : [];
      if (!Array.isArray(results) || results.length === 0) {
        setLocStatus(
          t("Location not found. Try adding the district or state name, or enter coordinates manually."),
        );
        return;
      }
      const match = results[0];
      setLatInput(Number(match.lat).toFixed(6));
      setLonInput(Number(match.lon).toFixed(6));
      setReports((current) => ({ ...current, risk: undefined }));
      setLocStatus(
        t("Location set to:") + " " + (match.display_name || query),
      );
    } catch {
      setLocStatus(
        t("Could not search location right now. Enter coordinates manually or use your current location."),
      );
    } finally {
      setSearchingPlace(false);
    }
  }

  function useDeviceLocation() {
    if (!navigator.geolocation) {
      setLocStatus(
        t("Geolocation is not supported on this device. Enter coordinates manually or leave blank."),
      );
      return;
    }
    setLocStatus(t("Getting location…"));
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLatInput(position.coords.latitude.toFixed(6));
        setLonInput(position.coords.longitude.toFixed(6));
        setReports((current) => ({ ...current, risk: undefined }));
        setLocStatus(t("Location added from device."));
      },
      () => {
        setLocStatus(
          t("Could not get device location. Enter coordinates manually or leave blank."),
        );
      },
      { timeout: 10000 },
    );
  }
  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  async function fetchRiskSafely(latitude, longitude) {
    if (latitude == null || longitude == null) {
      return {
        status: "unavailable",
        message: t(
          "Risk estimate unavailable. Add field latitude and longitude to check regional fire risk.",
        ),
      };
    }
    try {
      return await api.risk({ latitude, longitude });
    } catch (err) {
      return {
        status: "unavailable",
        message: err?.message || t("Risk estimate unavailable."),
      };
    }
  }

  async function submit(event) {
    event.preventDefault();
    const action = event.nativeEvent.submitter?.value || "save";
    const data = Object.fromEntries(new FormData(event.currentTarget));
    const {
      land_area_acres,
      state: rawState,
      district: rawDistrict,
      available_quantity_t: rawQty,
      asking_price_per_tonne_inr: rawAskPrice,
      latitude: rawLat,
      longitude: rawLon,
      ...details
    } = data;

    const stateValue = String(rawState || profile?.state || "").trim();
    const districtValue = String(
      rawDistrict || profile?.district || "",
    ).trim();

    if (
      action !== "estimate" &&
      details.field_clearing_deadline &&
      details.harvest_date &&
      details.field_clearing_deadline < details.harvest_date
    ) {
      setError(t("Choose a field-clearing date on or after harvest."));
      return;
    }

    if (action === "estimate") {
      const acres = Number(land_area_acres);
      if (!details.crop_type) {
        setError(t("Choose a crop before estimating residue."));
        return;
      }
      if (!(acres > 0)) {
        setError(t("Enter land area in acres to estimate residue."));
        return;
      }
      if (!stateValue || !districtValue) {
        setError(
          t("Enter state and district to estimate residue."),
        );
        return;
      }
      setBusy(action);
      setError("");
      try {
        const result = await api.estimate({
          crop_type: details.crop_type,
          state: stateValue,
          district: districtValue,
          area_ha: Number((acres * ACRES_TO_HECTARES).toFixed(6)),
        });
        const amount = Number(
          result?.estimates?.generated_residue_t ??
            result?.estimated_quantity ??
            result?.quantity ??
            result?.estimated_residue,
        );
        if (!(amount > 0))
          throw new Error(t("The estimate did not return a usable quantity."));
        setReports((current) => ({ ...current, estimated_quantity: amount }));
      } catch (err) {
        setError(err.message);
      } finally {
        setBusy("");
      }
      return;
    }

    let latitude = null;
    let longitude = null;
    try {
      latitude = parseCoordinate(
        rawLat,
        -90,
        90,
        t("Latitude must be between -90 and 90."),
      );
      longitude = parseCoordinate(
        rawLon,
        -180,
        180,
        t("Longitude must be between -180 and 180."),
      );
      if ((latitude == null) !== (longitude == null)) {
        throw new Error(
          t("Enter both latitude and longitude, or leave both blank."),
        );
      }
    } catch (coordErr) {
      setError(coordErr.message);
      return;
    }

    const availableQuantity = Number(rawQty);
    const askingPrice = Number(rawAskPrice);
    if (action === "save") {
      if (!stateValue || !districtValue) {
        setError(t("Enter state and district for this listing."));
        return;
      }
      if (!(availableQuantity > 0)) {
        setError(
          t("Enter the farmer-confirmed available quantity in tonnes."),
        );
        return;
      }
      if (!(askingPrice > 0)) {
        setError(t("Enter your asking price per tonne in INR."));
        return;
      }
    }

    const landAreaAcresNum = Number(land_area_acres);
    const landAreaHa =
      landAreaAcresNum > 0
        ? Number((landAreaAcresNum * ACRES_TO_HECTARES).toFixed(6))
        : null;

    setBusy(action);
    setError("");
    try {
      if (action === "assess") {
        const [risk, quality] = await Promise.all([
          fetchRiskSafely(latitude, longitude),
          file
            ? api.quality(file, details.harvest_date, details.storage_conditions)
            : null,
        ]);
        setReports((current) => ({ ...current, risk, quality }));
      } else {
        const risk =
          reports.risk ?? (await fetchRiskSafely(latitude, longitude));
        const quality =
          reports.quality ??
          (file
            ? await api.quality(
                file,
                details.harvest_date,
                details.storage_conditions,
              )
            : null);
        setReports((current) => ({ ...current, risk, quality }));

        const apiPayload = {
          farmer_id: farmerId,
          crop_type: details.crop_type,
          state: stateValue,
          district: districtValue,
          available_quantity_t: availableQuantity,
          asking_price_per_tonne_inr: askingPrice,
          harvest_date: details.harvest_date,
          field_clearing_deadline: details.field_clearing_deadline,
          storage_conditions: details.storage_conditions,
          ...(landAreaHa != null ? { land_area_ha: landAreaHa } : {}),
          ...(latitude != null && longitude != null
            ? { latitude, longitude }
            : {}),
        };
        const localExtras = {
          quantity: availableQuantity,
          ...(reports.estimated_quantity != null
            ? { estimated_generated_residue_t: reports.estimated_quantity }
            : {}),
          risk: risk?.status === "unavailable" ? null : risk,
          quality_report: quality,
        };
        const saved = await api.addResidue(apiPayload, localExtras);
        if (!demo && file && saved?.id) {
          try {
            await api.uploadResidueImage(saved.id, file);
          } catch (uploadErr) {
            console.warn("Image upload to S3 skipped:", uploadErr?.message);
          }
        }
        onSave();
      }
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy("");
    }
  }

  return (
    <form
      className="panel form"
      onSubmit={submit}
      onChange={(event) => {
        const name = event.target.name;
        if (["land_area_acres", "state", "district"].includes(name))
          setReports((current) => ({
            ...current,
            estimated_quantity: undefined,
          }));
        else if (name === "crop_type") setReports({});
        else if (name === "latitude" || name === "longitude")
          setReports((current) => ({ ...current, risk: undefined }));
      }}
    >
      <h2>{t("Add crop residue")}</h2>
      <fieldset className="form-grid" disabled={Boolean(busy)}>
        <CropField />
        <label>
          {t("Available quantity (tonnes)")}
          <input
            name="available_quantity_t"
            type="number"
            min="0.01"
            step="any"
            required
            placeholder={t("e.g. 12")}
          />
          <small>
            {t("Enter the quantity you confirm is available to sell.")}
          </small>
        </label>
        <label>
          {t("Asking price per tonne (₹)")}
          <input
            name="asking_price_per_tonne_inr"
            type="number"
            min="0.01"
            step="any"
            required
            placeholder={t("e.g. 2200")}
          />
          <small>
            {t("Your own asking price; recommendations remain optional.")}
          </small>
        </label>
        <label>
          {t("State")}
          <input
            type="text"
            name="state"
            required
            defaultValue={profile?.state ?? ""}
            placeholder={t("e.g. Punjab")}
          />
        </label>
        <label>
          {t("District")}
          <input
            type="text"
            name="district"
            required
            defaultValue={profile?.district ?? ""}
            placeholder={t("e.g. Ludhiana")}
          />
        </label>
        <label>
          {t("Harvest date")}
          <input required type="date" name="harvest_date" />
        </label>
        <label>
          {t("Clear the field by")}
          <input required type="date" name="field_clearing_deadline" />
        </label>
        <label className="full">
          {t("Where is the residue stored?")}
          <select required name="storage_conditions">
            {storageConditions.map((condition) => (
              <option key={condition} value={condition}>
                {t(condition)}
              </option>
            ))}
          </select>
        </label>
        <label className="full">
          {t("Search any farm location (village, town, or district)")}
          <div className="actions" style={{ marginTop: 6, flexWrap: "wrap" }}>
            <input
              type="text"
              value={placeQuery}
              onChange={(event) => setPlaceQuery(event.target.value)}
              placeholder={t("e.g. Karnal, Haryana or Ludhiana, Punjab")}
              style={{ flex: "1 1 220px" }}
            />
            <button
              type="button"
              className="button secondary"
              onClick={searchFarmLocation}
              disabled={searchingPlace}
            >
              {searchingPlace ? t("Searching…") : t("Find location")}
            </button>
          </div>
        </label>
        <div className="full actions">
          <button
            type="button"
            className="button secondary"
            onClick={useDeviceLocation}
          >
            {t("Use my current location")}
          </button>
          <small>
            {locStatus ||
              t(
                "Optional. Without coordinates, regional fire risk and distance matching may be unavailable.",
              )}
          </small>
        </div>
        <label>
          {t("Field latitude (optional)")}
          <input
            name="latitude"
            type="number"
            min="-90"
            max="90"
            step="any"
            value={latInput}
            onChange={(event) => setLatInput(event.target.value)}
            placeholder={t("e.g. 30.901")}
          />
        </label>
        <label>
          {t("Field longitude (optional)")}
          <input
            name="longitude"
            type="number"
            min="-180"
            max="180"
            step="any"
            value={lonInput}
            onChange={(event) => setLonInput(event.target.value)}
            placeholder={t("e.g. 75.857")}
          />
        </label>
        <details className="full estimate">
          <summary>{t("Estimate gross residue from land area (optional)")}</summary>
          <div className="form-grid">
            <label>
              {t("Land area (acres)")}
              <input
                type="number"
                min="0.01"
                step="any"
                name="land_area_acres"
              />
            </label>
            <button
              className="button secondary"
              value="estimate"
              formNoValidate
            >
              {t("Estimate residue")}
            </button>
          </div>
          {reports.estimated_quantity && (
            <p role="status">
              {t("Estimated gross residue (not auto-published as saleable):")}{" "}
              <strong>
                {number(reports.estimated_quantity)} {t("tonnes")}
              </strong>
            </p>
          )}
        </details>
        <div className="full upload">
          {preview ? (
            <img src={preview} alt={t("Selected crop residue")} />
          ) : (
            <Camera size={24} />
          )}
          <label>
            {t("Crop photo (optional)")}
            <small>
              {t(
                "Choose a clear photo of the straw. JPEG or PNG, up to 10 MB.",
              )}
            </small>
            <input
              type="file"
              name="photo"
              accept="image/jpeg,image/png"
              onChange={(event) => {
                const image = event.target.files[0];
                if (
                  image &&
                  (!["image/jpeg", "image/png"].includes(image.type) ||
                    image.size > 10 * 1024 * 1024)
                ) {
                  event.target.value = "";
                  setFile(null);
                  setError(t("Choose a JPEG or PNG image under 10 MB."));
                  return;
                }
                setFile(image ?? null);
                setError("");
              }}
            />
          </label>
        </div>
      </fieldset>
      {reports.quality && <QualityCard report={reports.quality} />}
      {reports.risk && <RiskCard report={reports.risk} />}
      {file && demo && (
        <p className="muted">
          {t(
            "Demo visual results are examples. Your photo stays on this device.",
          )}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {busy && <p role="status">{t("Working…")}</p>}
      <div className="actions">
        <button
          className="button primary"
          value="save"
          disabled={Boolean(busy)}
        >
          {t("Save listing")}
        </button>
        <button
          className="button secondary"
          value="assess"
          disabled={Boolean(busy)}
          formNoValidate
        >
          {t("Check photo & risk")}
        </button>
      </div>
    </form>
  );
}
