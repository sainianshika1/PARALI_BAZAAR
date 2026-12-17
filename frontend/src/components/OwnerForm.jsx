import { t } from "../locale";
import { useState } from "react";
import { api } from "../api";
import { CropField } from "./FarmerForm";

export default function OwnerForm({ ownerId, onSave }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function submit(event) {
    event.preventDefault();
    const { quantity, price, ...fields } = Object.fromEntries(
      new FormData(event.currentTarget),
    );
    setBusy(true);
    setError("");
    try {
      await api.addRequirement({
        ...fields,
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
