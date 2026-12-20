import { t } from "../locale";
import { useState } from "react";
import { api } from "../api";
import { CropField } from "./FarmerForm";

export default function OwnerForm({ ownerId, onSave }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [latInput, setLatInput] = useState("");
  const [lonInput, setLonInput] = useState("");
  const [locStatus, setLocStatus] = useState("");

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
  async function submit(event) {
    event.preventDefault();
    const { quantity, price, latitude, longitude, ...fields } =
      Object.fromEntries(new FormData(event.currentTarget));

    const latTrimmed = String(latitude ?? "").trim();
    const lonTrimmed = String(longitude ?? "").trim();
    if ((latTrimmed === "") !== (lonTrimmed === "")) {
      setError(t("Enter both latitude and longitude, or leave both blank."));
      return;
    }

    let coords = {};
    if (latTrimmed && lonTrimmed) {
      const lat = Number(latTrimmed);
      const lon = Number(lonTrimmed);
      if (
        !Number.isFinite(lat) ||
        lat < -90 ||
        lat > 90 ||
        !Number.isFinite(lon) ||
        lon < -180 ||
        lon > 180
      ) {
        setError(t("Enter valid coordinates (-90 to 90, -180 to 180)."));
        return;
      }
      coords = { latitude: lat, longitude: lon };
    }

    setBusy(true);
    setError("");
    try {
      await api.addRequirement({
        ...fields,
        ...coords,
        owner_id: ownerId,
        quantity: Number(quantity),
        price: Number(price),
      });
      onSave();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  return (
    <form className="panel form" onSubmit={submit}>
      <h2>{t("Post a biomass requirement")}</h2>
      <fieldset className="form-grid" disabled={busy}>
        <CropField />
        <label>
          {t("Quantity needed (tonnes)")}
          <input required name="quantity" type="number" min="0.01" step="any" />
        </label>
        <label>
          {t("Price per tonne (₹)")}
          <input required name="price" type="number" min="0.01" step="any" />
        </label>
        <label>
          {t("Collection deadline")}
          <input
            required
            name="deadline"
            type="date"
            min={new Date().toLocaleDateString("en-CA")}
          />
        </label>
        <div className="full actions">
          <button
            type="button"
            className="button secondary"
            onClick={useDeviceLocation}
          >
            {t("Use my location")}
          </button>
          <small>
            {locStatus ||
              t(
                "Optional. Without coordinates, distance-based matching may be unavailable.",
              )}
          </small>
        </div>
        <label>
          {t("Factory latitude (optional)")}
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
          {t("Factory longitude (optional)")}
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
        <label className="full">
          {t("Quality requirements")}
          <textarea
            name="quality_requirements"
            rows="3"
            required
            placeholder={t("e.g. Dry, with no visible contamination")}
          />
        </label>
      </fieldset>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      <button className="button primary" disabled={busy}>
        {busy ? t("Posting…") : t("Post requirement")}
      </button>
    </form>
  );
}
