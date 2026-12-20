import { useState } from "react";
import { Building2, CheckCircle2, Landmark, Trash2 } from "lucide-react";
import { api } from "../api";
import { t } from "../locale";

const COMMON_BANKS = [
  "State Bank of India",
  "Punjab National Bank",
  "HDFC Bank",
  "ICICI Bank",
  "Bank of Baroda",
  "Canara Bank",
  "Punjab & Sind Bank",
  "Axis Bank",
];

export default function BankAccountCard({ farmerId, account, onSave }) {
  const [editing, setEditing] = useState(!account);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [form, setForm] = useState({
    holder_name: account?.holder_name ?? "",
    bank_name: account?.bank_name ?? "",
    account_number: "",
    confirm_account_number: "",
    ifsc: account?.ifsc ?? "",
    upi_id: account?.upi_id ?? "",
  });

  function updateField(key, value) {
    setForm((prev) => ({ ...prev, [key]: value }));
    setError("");
    setNotice("");
  }

  function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      const saved = api.saveBankAccount(farmerId, form);
      setEditing(false);
      setForm((prev) => ({
        ...prev,
        account_number: "",
        confirm_account_number: "",
      }));
      setNotice(t("Bank account linked for demo payouts."));
      onSave?.(saved);
    } catch (err) {
      setError(err.message);
    }
  }

  function handleRemove() {
    api.removeBankAccount(farmerId);
    setForm({
      holder_name: "",
      bank_name: "",
      account_number: "",
      confirm_account_number: "",
      ifsc: "",
      upi_id: "",
    });
    setEditing(true);
    setNotice(t("Bank account removed."));
    onSave?.(null);
  }

  return (
    <section className="panel bank-card">
      <div className="card-top">
        <span className="tile-icon">
          <Landmark size={20} />
        </span>
        <div>
          <h3>{t("Linked bank account")}</h3>
          <small>{t("Demo only — no real money or banking data sent")}</small>
        </div>
        {account && !editing && (
          <span className="pill status">
            <CheckCircle2 size={14} /> {t("Linked (demo)")}
          </span>
        )}
      </div>

      {notice && (
        <p className="notice" role="status">
          {notice}
        </p>
      )}
      {error && (
        <p className="error" role="alert">
          {error}
        </p>
      )}

      {account && !editing ? (
        <div className="bank-summary">
          <div className="bank-summary-grid">
            <div>
              <small>{t("Account holder")}</small>
              <strong>{account.holder_name}</strong>
            </div>
            <div>
              <small>{t("Bank name")}</small>
              <strong>
                <Building2 size={14} /> {account.bank_name}
              </strong>
            </div>
            <div>
              <small>{t("Account number")}</small>
              <strong className="mono-num">{account.masked_account}</strong>
            </div>
            <div>
              <small>{t("IFSC code")}</small>
              <strong className="mono-num">{account.ifsc}</strong>
            </div>
            {account.upi_id && (
              <div>
                <small>{t("UPI ID")}</small>
                <strong>{account.upi_id}</strong>
              </div>
            )}
          </div>
          <div className="actions">
            <button
              type="button"
              className="button secondary"
              onClick={() => {
                setEditing(true);
                setNotice("");
                setError("");
              }}
            >
              {t("Update bank account")}
            </button>
            <button
              type="button"
              className="button secondary"
              onClick={handleRemove}
            >
              <Trash2 size={15} /> {t("Remove")}
            </button>
          </div>
        </div>
      ) : (
        <form className="form" onSubmit={handleSubmit}>
          <fieldset className="form-grid">
            <label>
              {t("Account holder name")}
              <input
                type="text"
                required
                value={form.holder_name}
                onChange={(e) => updateField("holder_name", e.target.value)}
                placeholder={t("Name as on bank passbook")}
              />
            </label>
            <label>
              {t("Bank name")}
              <input
                type="text"
                list="common-banks"
                required
                value={form.bank_name}
                onChange={(e) => updateField("bank_name", e.target.value)}
                placeholder={t("e.g. State Bank of India")}
              />
              <datalist id="common-banks">
                {COMMON_BANKS.map((bank) => (
                  <option key={bank} value={bank} />
                ))}
              </datalist>
            </label>
            <label>
              {t("Account number")}
              <input
                type="text"
                inputMode="numeric"
                required
                maxLength={18}
                value={form.account_number}
                onChange={(e) =>
                  updateField(
                    "account_number",
                    e.target.value.replace(/\D/g, ""),
                  )
                }
                placeholder={t("9 to 18 digits")}
              />
            </label>
            <label>
              {t("Confirm account number")}
              <input
                type="text"
                inputMode="numeric"
                required
                maxLength={18}
                value={form.confirm_account_number}
                onChange={(e) =>
                  updateField(
                    "confirm_account_number",
                    e.target.value.replace(/\D/g, ""),
                  )
                }
                placeholder={t("Re-enter account number")}
              />
            </label>
            <label>
              {t("IFSC code")}
              <input
                type="text"
                required
                maxLength={11}
                value={form.ifsc}
                onChange={(e) =>
                  updateField("ifsc", e.target.value.toUpperCase())
                }
                placeholder={t("e.g. SBIN0001234")}
              />
            </label>
            <label>
              {t("UPI ID (optional)")}
              <input
                type="text"
                value={form.upi_id}
                onChange={(e) => updateField("upi_id", e.target.value)}
                placeholder={t("e.g. farmer@upi")}
              />
            </label>
          </fieldset>
          <div className="actions">
            <button type="submit" className="button primary">
              {t("Save bank account")}
            </button>
            {account && (
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  setEditing(false);
                  setError("");
                }}
              >
                {t("Cancel")}
              </button>
            )}
          </div>
        </form>
      )}
    </section>
  );
}
