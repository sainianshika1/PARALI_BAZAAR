import { t } from "../locale";
import { useEffect, useId, useState } from "react";
import { Camera } from "lucide-react";
import { api, demo, number } from "../api";
import QualityCard from "./QualityCard";
import RiskCard from "./RiskCard";

export const crops = ["Paddy", "Wheat", "Maize", "Sugarcane", "Other"];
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
        {crops.map((crop) => (
          <option key={crop} value={crop}>
            {t(crop)}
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
          {t("Location")}
          <input
            name="location"
            placeholder={t("Village or city, district")}
            required
            maxLength={150}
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

export default function FarmerForm({ farmerId, onSave }) {
  const [file, setFile] = useState(null);
  const [preview, setPreview] = useState("");
  const [reports, setReports] = useState({});
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    if (!file) {
      setPreview("");
      return;
    }
    const url = URL.createObjectURL(file);
    setPreview(url);
    return () => URL.revokeObjectURL(url);
  }, [file]);

  async function submit(event) {
    event.preventDefault();
    const action = event.nativeEvent.submitter?.value || "save";
    const data = Object.fromEntries(new FormData(event.currentTarget));
    const { land_area, crop_yield, residue_ratio, quantity, ...details } = data;
    const estimateInputs = {
      crop_type: details.crop_type,
      land_area: Number(land_area),
      crop_yield: Number(crop_yield),
      residue_ratio: Number(residue_ratio),
    };
    const fields = { ...details, farmer_id: farmerId };
    if (fields.field_clearing_deadline < fields.harvest_date) {
      setError(t("Choose a field-clearing date on or after harvest."));
      return;
    }
    if (
      action === "estimate" &&
      (!estimateInputs.land_area ||
        !estimateInputs.crop_yield ||
        !estimateInputs.residue_ratio)
    ) {
      setError(
        t(
          "Enter land area, crop yield, and the residue ratio to estimate quantity.",
        ),
      );
      return;
    }
    if (action === "save" && !Number(quantity) && !reports.estimated_quantity) {
      setError(
        t("Enter the available quantity or calculate an estimate first."),
      );
      return;
    }
    setBusy(action);
    setError("");
    try {
      if (action === "estimate") {
        const result = await api.estimate(estimateInputs);
        const amount = Number(
          result.estimated_quantity ??
            result.quantity ??
            result.estimated_residue,
        );
        if (!(amount > 0))
          throw new Error(t("The estimate did not return a usable quantity."));
        setReports({ ...reports, estimated_quantity: amount });
      } else if (action === "assess") {
        const [risk, quality] = await Promise.all([
          api.risk(fields),
          file
            ? api.quality(file, fields.harvest_date, fields.storage_conditions)
            : null,
        ]);
        setReports({ ...reports, risk, quality });
      } else {
        const riskInputs = {
          ...fields,
          quantity: Number(quantity) || reports.estimated_quantity,
        };
        const risk = reports.risk ?? (await api.risk(riskInputs));
        const quality =
          reports.quality ??
          (file
            ? await api.quality(
                file,
                fields.harvest_date,
                fields.storage_conditions,
              )
            : null);
        setReports((current) => ({ ...current, risk, quality }));
        await api.addResidue({
          ...riskInputs,
          risk,
          quality_report: quality,
          image_reference: quality?.image_reference ?? null,
        });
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
        if (["land_area", "crop_yield", "residue_ratio"].includes(name))
          setReports((current) => ({
            ...current,
            estimated_quantity: undefined,
          }));
        else if (name === "crop_type") setReports({});
        else if (name)
          setReports((current) => ({
            estimated_quantity: current.estimated_quantity,
          }));
      }}
    >
      <h2>{t("Add crop residue")}</h2>
      <fieldset className="form-grid" disabled={Boolean(busy)}>
        <CropField />
        <label>
          {t("Available quantity (tonnes)")}
          <input
            name="quantity"
            type="number"
            min="0.01"
            step="any"
            placeholder={
              reports.estimated_quantity
                ? number(reports.estimated_quantity)
                : "e.g. 12"
            }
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
            <option value="In the field">{t("In the field")}</option>
            <option value="Covered">{t("Covered")}</option>
            <option value="Indoors">{t("Indoors")}</option>
            <option value="Uncovered pile">{t("Uncovered pile")}</option>
          </select>
        </label>
        <details className="full estimate">
          <summary>{t("Estimate quantity from land area")}</summary>
          <div className="form-grid">
            <label>
              {t("Land area (acres)")}
              <input type="number" min="0.01" step="any" name="land_area" />
            </label>
            <label>
              {t("Crop yield (tonnes per acre)")}
              <input type="number" min="0.01" step="any" name="crop_yield" />
            </label>
            <label>
              {t("Residue-to-crop ratio")}
              <input
                type="number"
                min="0.01"
                step="any"
                name="residue_ratio"
                placeholder={t("e.g. 1.2")}
              />
            </label>
            <button
              className="button secondary"
              value="estimate"
              formNoValidate
            >
              {t("Estimate quantity")}
            </button>
          </div>
          {reports.estimated_quantity && (
            <p role="status">
              {t("Estimated residue:")}{" "}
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
                "Choose a clear photo of the straw. JPEG, PNG, or WebP, up to 10 MB.",
              )}
            </small>
            <input
              type="file"
              name="photo"
              accept="image/jpeg,image/png,image/webp"
              onChange={(event) => {
                const image = event.target.files[0];
                if (
                  image &&
                  (!["image/jpeg", "image/png", "image/webp"].includes(
                    image.type,
                  ) ||
                    image.size > 10 * 1024 * 1024)
                ) {
                  event.target.value = "";
                  setFile(null);
                  setError(t("Choose a JPEG, PNG, or WebP image under 10 MB."));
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
            "Demo quality results are examples. Your photo stays on this device.",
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
        >
          {t("Check quality & risk")}
        </button>
      </div>
    </form>
  );
}
