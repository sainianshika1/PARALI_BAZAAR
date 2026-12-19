import { t } from "../locale";
import { useState } from "react";
import { ClipboardCheck } from "lucide-react";
import { api, money, number } from "../api";
import { cropLabel } from "./FarmerForm";

export default function OrderCard({ order, role, actorId, onChange }) {
  const status = order.status?.toLowerCase();
  const quantity =
    order.offered_quantity_t ??
    order.matched_quantity_t ??
    order.accepted_quantity ??
    0;
  const price =
    order.agreed_price_per_tonne_inr ??
    order.offered_price_per_tonne_inr ??
    order.offered_price ??
    0;
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [deliveredQty, setDeliveredQty] = useState(String(quantity || ""));
  const [qualityNotes, setQualityNotes] = useState("");
  const isOpenOffer = ["pending", "offered"].includes(status);

  async function update(next, extra = {}) {
    setBusy(true);
    setError("");
    try {
      await api.orderStatus(order.id, next, role, actorId, extra);
      onChange(next);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  function completeOrder(event) {
    event.preventDefault();
    const delivered = Number(deliveredQty);
    if (!(delivered > 0)) {
      setError(t("Enter the actual quantity delivered in tonnes."));
      return;
    }
    if (quantity > 0 && delivered > Number(quantity)) {
      setError(
        t("Delivered quantity cannot exceed the accepted order quantity."),
      );
      return;
    }
    const notes = qualityNotes.trim();
    update("completed", {
      actual_quantity_delivered_t: delivered,
      ...(notes ? { verified_quality_notes: notes } : {}),
    });
  }

  return (
    <article className="panel order-card">
      <div className="card-top">
        <span className="tile-icon">
          <ClipboardCheck size={20} />
        </span>
        <div>
          <h3>
            {order.crop_type
              ? cropLabel(order.crop_type) + " · " + t("Purchase offer")
              : t("Purchase offer")}
          </h3>
          <p>{order.partner ?? t("Order #") + order.id}</p>
        </div>
        <span
          className={
            "pill status " +
            (status === "rejected" || status === "cancelled"
              ? "high"
              : isOpenOffer
                ? "medium"
                : "")
          }
        >
          {status === "offered" ? t("Pending") : t(status) || t("Pending")}
        </span>
      </div>

      <p>
        <strong>
          {number(quantity)} {t("tonnes")}
        </strong>{" "}
        {t("at")} {money(price)} {t("per tonne")}
      </p>
      <p>
        {t("Total offer")} <strong>{money(quantity * price)}</strong>
      </p>
      {order.actual_quantity_delivered_t != null && (
        <p>
          {t("Delivered:")}{" "}
          <strong>
            {number(order.actual_quantity_delivered_t)} {t("tonnes")}
          </strong>
        </p>
      )}
      {order.verified_quality_notes && (
        <small>
          {t("Quality notes:")} {order.verified_quality_notes}
        </small>
      )}
      {(order.residue_id != null || order.requirement_id != null) && (
        <small>
          {order.residue_id != null ? `${t("Listing")} #${order.residue_id}` : ""}
          {order.residue_id != null && order.requirement_id != null ? " · " : ""}
          {order.requirement_id != null
            ? `${t("Requirement")} #${order.requirement_id}`
            : ""}
        </small>
      )}

      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {role === "farmer" && isOpenOffer && (
        <div className="actions">
          <button
            className="button primary"
            disabled={busy}
            onClick={() => update("accepted")}
          >
            {t("Accept offer")}
          </button>
          <button
            className="button secondary"
            disabled={busy}
            onClick={() => update("rejected")}
          >
            {t("Decline")}
          </button>
        </div>
      )}

      {role === "owner" && isOpenOffer && (
        <div className="actions">
          <button
            className="button secondary"
            disabled={busy}
            onClick={() => update("cancelled")}
          >
            {t("Cancel offer")}
          </button>
        </div>
      )}

      {role === "owner" && status === "accepted" && (
        <form className="form" onSubmit={completeOrder}>
          <p>
            {t(
              "Verify the quality and actual delivered quantity (short delivery is allowed; excess is not).",
            )}
          </p>
          <fieldset className="form-grid" disabled={busy}>
            <label>
              {t("Actual delivered (tonnes)")}
              <input
                type="number"
                required
                min="0.01"
                max={quantity || undefined}
                step="any"
                value={deliveredQty}
                onChange={(event) => {
                  setDeliveredQty(event.target.value);
                  setError("");
                }}
              />
            </label>
            <label>
              {t("Quality notes (optional)")}
              <input
                type="text"
                maxLength={250}
                placeholder={t("e.g. Dry bales verified on site")}
                value={qualityNotes}
                onChange={(event) => setQualityNotes(event.target.value)}
              />
            </label>
          </fieldset>
          <button className="button primary" disabled={busy}>
            {busy ? t("Saving…") : t("Complete order")}
          </button>
        </form>
      )}
    </article>
  );
}
