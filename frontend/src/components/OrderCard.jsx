import { t } from "../locale";
import { useState } from "react";
import {
  AlertTriangle,
  CheckCircle2,
  ClipboardCheck,
  KeyRound,
  Landmark,
  Lock,
  Receipt,
  Scale,
  ShieldCheck,
  Wallet,
} from "lucide-react";
import { api, money, number } from "../api";
import { cropLabel } from "./FarmerForm";

const CHECKLIST_ITEMS = [
  "Dry straw, free of rain dampness",
  "No visible mould or rot",
  "Matches agreed crop & clean of mud/debris",
  "Ready and accessible for loading",
];

const STEPS = [
  ["terms", "Agreed"],
  ["inspection", "Inspect"],
  ["funds", "Funds"],
  ["weigh", "Weigh"],
  ["otp", "OTP"],
  ["done", "Done"],
];

function computeBreakdown(qty, unitPrice, order) {
  const farmerRate = Number(order.farmer_commission_rate_pct ?? 2.5);
  const buyerRate = Number(order.buyer_commission_rate_pct ?? 2.5);
  const gross = Number((qty * unitPrice).toFixed(2));
  const farmerFee =
    order.farmer_commission_inr != null
      ? Number(order.farmer_commission_inr)
      : Number(((gross * farmerRate) / 100).toFixed(2));
  const buyerFee =
    order.buyer_commission_inr != null
      ? Number(order.buyer_commission_inr)
      : Number(((gross * buyerRate) / 100).toFixed(2));
  const totalFee =
    order.total_platform_commission_inr != null
      ? Number(order.total_platform_commission_inr)
      : Number((farmerFee + buyerFee).toFixed(2));
  const farmerProceeds =
    order.farmer_proceeds_before_other_expenses_inr != null
      ? Number(order.farmer_proceeds_before_other_expenses_inr)
      : Number((gross - farmerFee).toFixed(2));
  const buyerPayable =
    order.buyer_total_payable_inr != null
      ? Number(order.buyer_total_payable_inr)
      : Number((gross + buyerFee).toFixed(2));
  return {
    farmerRate,
    buyerRate,
    gross,
    farmerFee,
    buyerFee,
    totalFee,
    farmerProceeds,
    buyerPayable,
  };
}

function generatePickupOtp() {
  return String(Math.floor(100000 + Math.random() * 900000));
}

const PAYMENT_METHODS = [
  ["upi", "UPI (demo)"],
  ["bank_transfer", "Bank transfer / NEFT (demo)"],
  ["escrow_wallet", "Escrow wallet (demo)"],
];

export default function OrderCard({ order, role, actorId, onChange }) {
  const status = order.status?.toLowerCase();
  const pickup = order.pickup ?? {};
  const isOwner = role === "owner";
  const isFarmer = role === "farmer";
  const isOpenOffer = ["pending", "offered"].includes(status);

  const quantity = Number(
    order.offered_quantity_t ??
      order.matched_quantity_t ??
      order.accepted_quantity ??
      0,
  );
  const price = Number(
    order.agreed_price_per_tonne_inr ??
      order.offered_price_per_tonne_inr ??
      order.offered_price ??
      0,
  );
  const deliveredQty =
    order.actual_quantity_delivered_t != null
      ? Number(order.actual_quantity_delivered_t)
      : pickup.net_weight_t != null
        ? Number(pickup.net_weight_t)
        : null;

  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [checks, setChecks] = useState(
    pickup.checklist ?? CHECKLIST_ITEMS.map(() => false),
  );
  const [rejectReason, setRejectReason] = useState(pickup.reject_reason ?? "");
  const [showRejectBox, setShowRejectBox] = useState(false);
  const [emptyWeight, setEmptyWeight] = useState(
    pickup.empty_weight_t != null ? String(pickup.empty_weight_t) : "",
  );
  const [loadedWeight, setLoadedWeight] = useState(
    pickup.loaded_weight_t != null ? String(pickup.loaded_weight_t) : "",
  );
  const [otpInput, setOtpInput] = useState("");
  const [showDisputeBox, setShowDisputeBox] = useState(false);
  const [disputeReason, setDisputeReason] = useState(
    pickup.dispute_reason ?? "",
  );
  const [paymentMethod, setPaymentMethod] = useState(
    pickup.payment_method ?? "upi",
  );
  const farmerBank = order.farmer_bank ?? null;

  // Determine current stage
  let stage = "terms";
  if (status === "completed") stage = "done";
  else if (pickup.stage === "disputed") stage = "disputed";
  else if (pickup.stage === "inspection_rejected") stage = "inspection_rejected";
  else if (pickup.stage) stage = pickup.stage;
  else if (status === "accepted") stage = "inspection";

  const stepOrder = ["terms", "inspection", "funds", "weigh", "otp", "done"];
  const currentStepIdx = Math.max(
    0,
    stage === "disputed" || stage === "inspection_rejected"
      ? 1
      : stepOrder.indexOf(stage),
  );

  const previewNet =
    emptyWeight !== "" &&
    loadedWeight !== "" &&
    Number.isFinite(Number(emptyWeight)) &&
    Number.isFinite(Number(loadedWeight))
      ? Number((Number(loadedWeight) - Number(emptyWeight)).toFixed(3))
      : null;

  const settlementQty =
    status === "completed" && deliveredQty != null
      ? deliveredQty
      : pickup.net_weight_t != null
        ? Number(pickup.net_weight_t)
        : quantity;
  const breakdown = computeBreakdown(settlementQty, price, order);

  function savePickup(patch) {
    setError("");
    api.savePickupProgress(order.id, patch);
    onChange(order.status);
  }

  async function updateStatus(next, extra = {}) {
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

  function handlePassInspection() {
    if (!checks.every(Boolean)) {
      setError(t("Please complete all inspection checklist items before passing."));
      return;
    }
    savePickup({
      stage: "weigh",
      inspection_status: "passed",
      checklist: checks,
      funds_status: "secured_simulated",
      inspected_at: new Date().toISOString(),
    });
  }

  function handleRejectInspection() {
    if (!rejectReason.trim()) {
      setError(t("Enter a reason before rejecting the material."));
      return;
    }
    savePickup({
      stage: "inspection_rejected",
      inspection_status: "rejected",
      reject_reason: rejectReason.trim(),
      checklist: checks,
      payout_status: "paused",
    });
  }

  function handleRecordWeights(event) {
    event.preventDefault();
    const empty = Number(emptyWeight);
    const loaded = Number(loadedWeight);
    if (!(empty > 0) || !(loaded > 0)) {
      setError(t("Enter both empty and loaded truck weights in tonnes."));
      return;
    }
    if (loaded <= empty) {
      setError(t("Loaded truck weight must be greater than empty truck weight."));
      return;
    }
    const net = Number((loaded - empty).toFixed(3));
    if (quantity > 0 && net > quantity) {
      setError(
        t("Net delivered weight cannot exceed the agreed order quantity."),
      );
      return;
    }
    savePickup({
      stage: "weigh",
      empty_weight_t: empty,
      loaded_weight_t: loaded,
      net_weight_t: net,
      owner_weight_confirmed: isOwner ? true : false,
      farmer_weight_confirmed: isFarmer ? true : false,
    });
  }

  function handleConfirmWeight() {
    const nextOwner = isOwner ? true : Boolean(pickup.owner_weight_confirmed);
    const nextFarmer = isFarmer ? true : Boolean(pickup.farmer_weight_confirmed);
    const bothConfirmed = nextOwner && nextFarmer;
    savePickup({
      owner_weight_confirmed: nextOwner,
      farmer_weight_confirmed: nextFarmer,
      ...(bothConfirmed
        ? {
            stage: "otp",
            pickup_otp: pickup.pickup_otp ?? generatePickupOtp(),
            weight_confirmed_at: new Date().toISOString(),
          }
        : {}),
    });
  }

  async function handleVerifyPickupOtp(event) {
    event.preventDefault();
    const entered = otpInput.trim();
    if (!/^\d{6}$/.test(entered)) {
      setError(t("Enter the 6-digit pickup OTP shared by the farmer."));
      return;
    }
    if (pickup.pickup_otp && entered !== String(pickup.pickup_otp)) {
      setError(t("Incorrect pickup OTP. Check with the farmer and try again."));
      return;
    }
    const finalWeight = Number(pickup.net_weight_t ?? quantity);
    api.savePickupProgress(order.id, {
      stage: "done",
      otp_verified: true,
      otp_verified_at: new Date().toISOString(),
      payout_status: "released_simulated",
    });
    await updateStatus("completed", {
      actual_quantity_delivered_t: finalWeight,
      verified_quality_notes:
        pickup.inspection_status === "passed"
          ? "Pickup inspection passed; truck weight confirmed and OTP verified (demo)."
          : "Pickup OTP verified (demo).",
    });
  }

  function handleReportDispute() {
    if (!disputeReason.trim()) {
      setError(t("Please describe the problem or dispute reason."));
      return;
    }
    savePickup({
      stage: "disputed",
      dispute_reason: disputeReason.trim(),
      dispute_by: role,
      dispute_at: new Date().toISOString(),
      payout_status: "paused",
    });
    setShowDisputeBox(false);
  }

  function handlePayDemo() {
    setError("");
    api.recordDemoPayment(order.id, {
      method: paymentMethod,
      amount: breakdown.buyerPayable,
      recipientBank: farmerBank,
    });
    onChange(order.status);
  }

  const canDispute =
    status === "accepted" &&
    stage !== "disputed" &&
    stage !== "inspection_rejected";

  return (
    <article className="panel order-card pickup-card">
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
            (status === "rejected" ||
            status === "cancelled" ||
            stage === "disputed" ||
            stage === "inspection_rejected"
              ? "high"
              : isOpenOffer
                ? "medium"
                : "")
          }
        >
          {stage === "disputed"
            ? t("Disputed")
            : stage === "inspection_rejected"
              ? t("Inspection rejected")
              : status === "offered"
                ? t("Pending")
                : t(status) || t("Pending")}
        </span>
      </div>

      {/* Demo safety banner */}
      {!isOpenOffer && status !== "rejected" && status !== "cancelled" && (
        <div className="pickup-demo-banner">
          {t("Demo only — no money moved")}
        </div>
      )}

      {/* Progress stepper for accepted & completed orders */}
      {(status === "accepted" || status === "completed") && (
        <div className="pickup-stepper" aria-label={t("Order progress")}>
          {STEPS.map(([key, label], idx) => (
            <div
              key={key}
              className={
                "pickup-step " +
                (idx < currentStepIdx || status === "completed"
                  ? "done"
                  : idx === currentStepIdx
                    ? "active"
                    : "")
              }
            >
              <span>{idx + 1}</span>
              <small>{t(label)}</small>
            </div>
          ))}
        </div>
      )}

      {/* Step 1: Agreed terms & fee breakdown */}
      <div className="pickup-section">
        <div className="pickup-terms-grid">
          <div>
            <small>{t("Agreed quantity")}</small>
            <strong>
              {number(quantity)} {t("tonnes")}
            </strong>
          </div>
          <div>
            <small>{t("Price per tonne")}</small>
            <strong>{money(price)}</strong>
          </div>
          <div>
            <small>{t("Gross value")}</small>
            <strong>{money(breakdown.gross)}</strong>
          </div>
          <div>
            <small>
              {isFarmer
                ? `${t("Farmer fee")} (${breakdown.farmerRate}%)`
                : `${t("Buyer fee")} (${breakdown.buyerRate}%)`}
            </small>
            <strong>
              {money(isFarmer ? breakdown.farmerFee : breakdown.buyerFee)}
            </strong>
          </div>
        </div>
        {order.quality_requirements && (
          <p className="pickup-quality-ref">
            <strong>{t("Quality requirements")}:</strong>{" "}
            {t(order.quality_requirements)}
          </p>
        )}
        <small>
          {isFarmer
            ? `${t("Proceeds after fee:")} ${money(breakdown.farmerProceeds)}`
            : `${t("Total payable (with fee):")} ${money(breakdown.buyerPayable)}`}{" "}
          · {t("Demo only — no money moved")}
        </small>
      </div>

      {/* Funds secured simulated badge + Buyer Payment Option */}
      {pickup.funds_status === "secured_simulated" &&
        status === "accepted" &&
        stage !== "disputed" && (
          <div className="pickup-status-banner secured">
            <Lock size={17} />
            <div style={{ width: "100%" }}>
              <strong>
                {pickup.payment_status === "paid_simulated"
                  ? t("Payment completed & secured — simulated")
                  : t("Funds secured — simulated")}
              </strong>
              <small>
                {pickup.payment_ref
                  ? `${t("Ref:")} ${pickup.payment_ref} · ${t("Demo only — no money moved")}`
                  : t("Demo only — no money moved")}
              </small>
              {farmerBank && (
                <small className="bank-recipient-line">
                  <Landmark size={13} /> {t("Recipient:")}{" "}
                  {farmerBank.bank_name} ({farmerBank.masked_account})
                </small>
              )}
              {isOwner && pickup.payment_status !== "paid_simulated" && (
                <div className="pay-demo-box">
                  <label>
                    <Wallet size={14} /> {t("Choose demo payment method")}
                    <select
                      value={paymentMethod}
                      onChange={(e) => setPaymentMethod(e.target.value)}
                    >
                      {PAYMENT_METHODS.map(([val, label]) => (
                        <option key={val} value={val}>
                          {t(label)}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    type="button"
                    className="button primary"
                    onClick={handlePayDemo}
                  >
                    {t("Pay now (demo)")} · {money(breakdown.buyerPayable)}
                  </button>
                </div>
              )}
            </div>
          </div>
        )}

      {/* Disputed / Paused state */}
      {stage === "disputed" && (
        <div className="pickup-status-banner danger">
          <AlertTriangle size={18} />
          <div>
            <strong>{t("Payout paused — dispute recorded")}</strong>
            <p>{pickup.dispute_reason}</p>
            <small>
              {t("Reported by")} {t(pickup.dispute_by ?? "owner")} ·{" "}
              {t("Funds will not be released automatically.")}
            </small>
          </div>
        </div>
      )}

      {/* Inspection rejected state */}
      {stage === "inspection_rejected" && (
        <div className="pickup-status-banner danger">
          <AlertTriangle size={18} />
          <div>
            <strong>{t("Material rejected at inspection — do not load")}</strong>
            <p>{pickup.reject_reason}</p>
            {isOwner && (
              <div className="actions">
                <button
                  type="button"
                  className="button secondary"
                  onClick={() =>
                    savePickup({
                      stage: "inspection",
                      inspection_status: null,
                      reject_reason: "",
                    })
                  }
                >
                  {t("Re-inspect")}
                </button>
                <button
                  type="button"
                  className="button secondary"
                  disabled={busy}
                  onClick={() => updateStatus("cancelled")}
                >
                  {t("Cancel order")}
                </button>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Step 2: Inspect at pickup */}
      {status === "accepted" && stage === "inspection" && (
        <div className="pickup-section">
          <h4>
            <ShieldCheck size={16} /> {t("Step 2: Inspect at pickup")}
          </h4>
          {isOwner ? (
            <>
              <div className="pickup-checklist">
                {CHECKLIST_ITEMS.map((item, idx) => (
                  <label key={item} className="pickup-check-item">
                    <input
                      type="checkbox"
                      checked={Boolean(checks[idx])}
                      onChange={(e) => {
                        const next = [...checks];
                        next[idx] = e.target.checked;
                        setChecks(next);
                        setError("");
                      }}
                    />
                    <span>{t(item)}</span>
                  </label>
                ))}
              </div>
              {showRejectBox ? (
                <div className="pickup-reason-box">
                  <label>
                    {t("Reason for rejecting material")}
                    <input
                      type="text"
                      value={rejectReason}
                      onChange={(e) => setRejectReason(e.target.value)}
                      placeholder={t("e.g. Straw is wet / damaged")}
                    />
                  </label>
                  <div className="actions">
                    <button
                      type="button"
                      className="button primary"
                      onClick={handleRejectInspection}
                    >
                      {t("Confirm rejection")}
                    </button>
                    <button
                      type="button"
                      className="button secondary"
                      onClick={() => setShowRejectBox(false)}
                    >
                      {t("Cancel")}
                    </button>
                  </div>
                </div>
              ) : (
                <div className="actions">
                  <button
                    type="button"
                    className="button primary"
                    onClick={handlePassInspection}
                  >
                    {t("Pass inspection & secure funds")}
                  </button>
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => setShowRejectBox(true)}
                  >
                    {t("Reject material")}
                  </button>
                </div>
              )}
            </>
          ) : (
            <p className="muted">
              {t(
                "Waiting for the buyer to complete the pickup inspection checklist before loading.",
              )}
            </p>
          )}
        </div>
      )}

      {/* Step 4: Weigh and load */}
      {status === "accepted" && stage === "weigh" && (
        <div className="pickup-section">
          <h4>
            <Scale size={16} /> {t("Step 4: Weigh and load")}
          </h4>
          <form className="form" onSubmit={handleRecordWeights}>
            <fieldset className="form-grid" disabled={busy}>
              <label>
                {t("Empty truck weight (t)")}
                <input
                  type="number"
                  step="any"
                  min="0.01"
                  required
                  value={emptyWeight}
                  onChange={(e) => {
                    setEmptyWeight(e.target.value);
                    setError("");
                  }}
                  placeholder={t("e.g. 4.5")}
                />
              </label>
              <label>
                {t("Loaded truck weight (t)")}
                <input
                  type="number"
                  step="any"
                  min="0.01"
                  required
                  value={loadedWeight}
                  onChange={(e) => {
                    setLoadedWeight(e.target.value);
                    setError("");
                  }}
                  placeholder={t("e.g. 12.5")}
                />
              </label>
            </fieldset>
            {previewNet != null && previewNet > 0 && (
              <p className="pickup-net-weight">
                {t("Calculated net delivered weight:")}{" "}
                <strong>
                  {number(previewNet)} {t("tonnes")}
                </strong>
              </p>
            )}
            <button type="submit" className="button secondary">
              {t("Save truck weights")}
            </button>
          </form>

          {pickup.net_weight_t != null && (
            <div className="pickup-weight-confirm">
              <p>
                {t("Recorded net weight:")}{" "}
                <strong>
                  {number(pickup.net_weight_t)} {t("tonnes")}
                </strong>
              </p>
              <div className="tags">
                <span
                  className={
                    "pill " + (pickup.owner_weight_confirmed ? "" : "neutral")
                  }
                >
                  {t("Buyer")}:{" "}
                  {pickup.owner_weight_confirmed
                    ? t("Confirmed")
                    : t("Pending")}
                </span>
                <span
                  className={
                    "pill " + (pickup.farmer_weight_confirmed ? "" : "neutral")
                  }
                >
                  {t("Farmer")}:{" "}
                  {pickup.farmer_weight_confirmed
                    ? t("Confirmed")
                    : t("Pending")}
                </span>
              </div>
              {!(isOwner
                ? pickup.owner_weight_confirmed
                : pickup.farmer_weight_confirmed) && (
                <button
                  type="button"
                  className="button primary"
                  onClick={handleConfirmWeight}
                >
                  <CheckCircle2 size={16} />
                  {t("Confirm net weight")}
                </button>
              )}
            </div>
          )}
        </div>
      )}

      {/* Step 5: Pickup OTP confirmation */}
      {status === "accepted" && stage === "otp" && (
        <div className="pickup-section">
          <h4>
            <KeyRound size={16} /> {t("Step 5: Confirm handover with OTP")}
          </h4>
          {isFarmer ? (
            <div className="pickup-otp-farmer">
              <small>{t("Your one-time pickup OTP (demo)")}</small>
              <strong className="pickup-otp-value">{pickup.pickup_otp}</strong>
              <p className="pickup-otp-warning">
                {t(
                  "Do not share this OTP until loading and net weight are agreed.",
                )}
              </p>
            </div>
          ) : (
            <form className="form" onSubmit={handleVerifyPickupOtp}>
              <p>
                {t(
                  "Entering this OTP confirms receipt of the recorded net quantity:",
                )}{" "}
                <strong>
                  {number(pickup.net_weight_t ?? quantity)} {t("tonnes")}
                </strong>
              </p>
              <label className="full">
                {t("Enter farmer's 6-digit pickup OTP")}
                <input
                  type="text"
                  inputMode="numeric"
                  maxLength={6}
                  required
                  value={otpInput}
                  onChange={(e) => {
                    setOtpInput(e.target.value.replace(/\D/g, ""));
                    setError("");
                  }}
                  placeholder={t("6-digit OTP")}
                />
              </label>
              <button className="button primary" disabled={busy}>
                {busy
                  ? t("Verifying…")
                  : t("Confirm pickup & release simulated payout")}
              </button>
            </form>
          )}
        </div>
      )}

      {/* Step 6: Completed receipt */}
      {status === "completed" && (
        <div className="pickup-receipt">
          <div className="pickup-status-banner released">
            <Receipt size={18} />
            <div>
              <strong>{t("Payout released — simulated")}</strong>
              <small>{t("Demo only — no money moved")}</small>
            </div>
          </div>
          <div className="pickup-receipt-rows">
            <div>
              <span>{t("Actual delivered weight")}</span>
              <strong>
                {number(deliveredQty ?? quantity)} {t("tonnes")}
              </strong>
            </div>
            <div>
              <span>{t("Agreed price")}</span>
              <strong>
                {money(price)} / {t("t")}
              </strong>
            </div>
            <div>
              <span>{t("Gross value")}</span>
              <strong>{money(breakdown.gross)}</strong>
            </div>
            <div>
              <span>
                {t("Farmer fee")} ({breakdown.farmerRate}%)
              </span>
              <strong>-{money(breakdown.farmerFee)}</strong>
            </div>
            <div>
              <span>
                {t("Buyer fee")} ({breakdown.buyerRate}%)
              </span>
              <strong>+{money(breakdown.buyerFee)}</strong>
            </div>
            <div className="total-row">
              <span>
                {isFarmer ? t("Farmer proceeds") : t("Buyer total payable")}
              </span>
              <strong>
                {money(
                  isFarmer ? breakdown.farmerProceeds : breakdown.buyerPayable,
                )}
              </strong>
            </div>
            {(pickup.payment_ref || pickup.recipient_bank_label) && (
              <div className="receipt-meta">
                {pickup.payment_ref && (
                  <span>
                    {t("Ref:")} {pickup.payment_ref}
                  </span>
                )}
                {pickup.recipient_bank_label && (
                  <span>{pickup.recipient_bank_label}</span>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {order.verified_quality_notes && (
        <small>
          {t("Quality notes:")} {order.verified_quality_notes}
        </small>
      )}
      {(order.residue_id != null || order.requirement_id != null) && (
        <small>
          {order.residue_id != null
            ? `${t("Listing")} #${order.residue_id}`
            : ""}
          {order.residue_id != null && order.requirement_id != null
            ? " · "
            : ""}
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

      {/* Open offer actions */}
      {isFarmer && isOpenOffer && (
        <div className="actions">
          <button
            className="button primary"
            disabled={busy}
            onClick={() => updateStatus("accepted")}
          >
            {t("Accept offer")}
          </button>
          <button
            className="button secondary"
            disabled={busy}
            onClick={() => updateStatus("rejected")}
          >
            {t("Decline")}
          </button>
        </div>
      )}

      {isOwner && isOpenOffer && (
        <div className="actions">
          <button
            className="button secondary"
            disabled={busy}
            onClick={() => updateStatus("cancelled")}
          >
            {t("Cancel offer")}
          </button>
        </div>
      )}

      {/* Problem / Dispute action */}
      {canDispute && (
        <div className="pickup-dispute-wrap">
          {showDisputeBox ? (
            <div className="pickup-reason-box">
              <label>
                {t("Describe the problem or dispute")}
                <input
                  type="text"
                  value={disputeReason}
                  onChange={(e) => setDisputeReason(e.target.value)}
                  placeholder={t("e.g. Weight mismatch or quality issue")}
                />
              </label>
              <div className="actions">
                <button
                  type="button"
                  className="button primary"
                  onClick={handleReportDispute}
                >
                  {t("Pause payout & record dispute")}
                </button>
                <button
                  type="button"
                  className="button secondary"
                  onClick={() => setShowDisputeBox(false)}
                >
                  {t("Cancel")}
                </button>
              </div>
            </div>
          ) : (
            <button
              type="button"
              className="dispute-link"
              onClick={() => setShowDisputeBox(true)}
            >
              <AlertTriangle size={15} />
              {t("Report a problem / Dispute")}
            </button>
          )}
        </div>
      )}
    </article>
  );
}
