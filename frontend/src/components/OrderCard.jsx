import { t } from "../locale";
import { useState } from "react";
import { ClipboardCheck } from "lucide-react";
import { api, money, number } from "../api";

export default function OrderCard({ order, role, onChange }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const status = order.status?.toLowerCase();
  async function update(next) {
    setBusy(true);
    setError("");
    try {
      await api.orderStatus(order.id, next);
      onChange(next);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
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
              ? t(order.crop_type) + " · " + t("Purchase offer")
              : t("Purchase offer")}
          </h3>
          <p>{order.partner ?? t("Order #") + order.id}</p>
        </div>
        <span
          className={
            "pill status " +
            (status === "rejected"
              ? "high"
              : ["pending", "offered"].includes(status)
                ? "medium"
                : "")
          }
        >
          {status === "offered" ? t("Pending") : t(status) || t("Pending")}
        </span>
      </div>
      <p>
        <strong>
          {number(order.accepted_quantity)} {t("tonnes")}
        </strong>{" "}
        {t("at")} {money(order.offered_price)} {t("per tonne")}
      </p>
      <p>
        {t("Total offer")}{" "}
        <strong>{money(order.accepted_quantity * order.offered_price)}</strong>
      </p>
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}
      {role === "farmer" && ["pending", "offered"].includes(status) && (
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
      {role === "owner" && status === "accepted" && (
        <>
          <p>
            {t(
              "Verify the quality and quantity after collection, then complete the order.",
            )}
          </p>
          <button
            className="button primary"
            disabled={busy}
            onClick={() => update("completed")}
          >
            {t("Complete order")}
          </button>
        </>
      )}
    </article>
  );
}
