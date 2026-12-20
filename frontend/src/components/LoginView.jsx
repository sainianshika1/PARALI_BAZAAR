import { useState } from "react";
import { Link } from "react-router-dom";
import { ArrowLeft, Building2, KeyRound, Phone, Wheat } from "lucide-react";
import { api, demo, getState, normalizePhone } from "../api";
import { t } from "../locale";
import { ProfileForm } from "./FarmerForm";
import Language from "./Language";
import { Brand } from "./Navbar";

export default function LoginView({
  initialRole = "farmer",
  allowRoleSwitch = false,
  onSuccess,
}) {
  const [role, setRole] = useState(initialRole);
  const [mode, setMode] = useState("login");
  const [phone, setPhone] = useState("");
  const [otp, setOtp] = useState("");
  const [otpSent, setOtpSent] = useState(false);
  const [demoOtp, setDemoOtp] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notFound, setNotFound] = useState(false);

  const farmer = role === "farmer";
  const demoAccount = demo
    ? (farmer ? getState().farmers : getState().owners)[0]
    : null;
  const demoPhone = demoAccount
    ? normalizePhone(demoAccount.contact ?? demoAccount.phone)
    : farmer
      ? "9876543210"
      : "9811223344";

  function switchRole(nextRole) {
    setRole(nextRole);
    setOtp("");
    setOtpSent(false);
    setDemoOtp("");
    setError("");
    setNotFound(false);
  }

  async function sendOtp(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setNotFound(false);
    try {
      const result = await api.requestOtp(role, phone);
      setOtpSent(true);
      setOtp("");
      setDemoOtp(result?.demo_otp ?? "");
    } catch (err) {
      setError(err.message);
      if (err.code === "NOT_FOUND") setNotFound(true);
    } finally {
      setBusy(false);
    }
  }

  async function verify(event) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const account = await api.verifyOtp(role, phone, otp);
      onSuccess(account, role);
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-shell">
      <header className="home-nav wrap">
        <Brand />
        <div className="actions">
          <Language />
          <Link className="button secondary" to="/">
            <ArrowLeft size={17} /> {t("Home")}
          </Link>
        </div>
      </header>

      <main id="main" className="auth-main">
        <div className="auth-container">
          <div className="auth-intro">
            <span className="pill">
              {farmer ? <Wheat size={15} /> : <Building2 size={15} />}{" "}
              {farmer ? t("Farmer login") : t("Industry owner login")}
            </span>
            <h1>
              {mode === "register"
                ? farmer
                  ? t("Create your farmer account")
                  : t("Create your business account")
                : farmer
                  ? t("Log in to your farmer account")
                  : t("Log in to your industry account")}
            </h1>
            <p>
              {t(
                "Sign in easily with your 10-digit mobile number and a one-time password.",
              )}
            </p>
          </div>

          {allowRoleSwitch && (
            <div className="auth-tabs" role="tablist" aria-label={t("Choose role")}>
              <button
                type="button"
                role="tab"
                aria-selected={farmer}
                className={farmer ? "button primary" : "button secondary"}
                onClick={() => switchRole("farmer")}
              >
                <Wheat size={17} /> {t("Farmer")}
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={!farmer}
                className={!farmer ? "button primary" : "button secondary"}
                onClick={() => switchRole("owner")}
              >
                <Building2 size={17} /> {t("Industry buyer")}
              </button>
            </div>
          )}

          {mode === "register" ? (
            <div className="auth-register">
              <ProfileForm
                role={role}
                initialPhone={normalizePhone(phone)}
                onSave={() => {
                  const table = farmer ? "farmers" : "owners";
                  const latest = getState()[table].at(-1);
                  onSuccess(latest, role);
                }}
              />
              <button
                type="button"
                className="button secondary"
                onClick={() => {
                  setMode("login");
                  setError("");
                }}
              >
                {t("Already registered? Log in with phone number")}
              </button>
            </div>
          ) : (
            <section className="panel auth-card">
              {demoPhone && (
                <div className="notice demo-hint">
                  <span>
                    {t("Demo login:")}{" "}
                    <strong>{demoPhone}</strong> · {t("OTP:")}{" "}
                    <strong>123456</strong>
                    {demoAccount
                      ? ` (${farmer ? demoAccount.name : demoAccount.industry_name})`
                      : ""}
                  </span>
                  <button
                    type="button"
                    className="button secondary"
                    onClick={() => {
                      setPhone(demoPhone);
                      setError("");
                      setNotFound(false);
                    }}
                  >
                    {t("Use demo number")}
                  </button>
                </div>
              )}

              {!otpSent ? (
                <form className="form" onSubmit={sendOtp}>
                  <fieldset className="form-grid" disabled={busy}>
                    <label className="full">
                      {t("Phone number")}
                      <div className="phone-input">
                        <span className="phone-prefix" aria-hidden="true">
                          <Phone size={16} /> +91
                        </span>
                        <input
                          type="tel"
                          inputMode="numeric"
                          name="phone"
                          required
                          autoComplete="tel-national"
                          placeholder={t("Enter 10-digit mobile number")}
                          value={phone}
                          onChange={(event) => {
                            setPhone(event.target.value);
                            setError("");
                            setNotFound(false);
                          }}
                          maxLength={15}
                        />
                      </div>
                    </label>
                  </fieldset>

                  {error && (
                    <p className="error" role="alert">
                      {error}
                    </p>
                  )}

                  <div className="actions">
                    <button className="button primary" disabled={busy}>
                      {busy ? t("Sending OTP…") : t("Send OTP")}
                    </button>
                    <button
                      type="button"
                      className="button secondary"
                      onClick={() => {
                        setMode("register");
                        setError("");
                      }}
                    >
                      {notFound
                        ? t("Register this number")
                        : t("New user? Register")}
                    </button>
                  </div>
                </form>
              ) : (
                <form className="form" onSubmit={verify}>
                  <p>
                    {t("Enter the 6-digit OTP sent to")}{" "}
                    <strong>+91 {normalizePhone(phone)}</strong>
                  </p>

                  {demoOtp && (
                    <div className="notice" role="status">
                      {t("Demo OTP code:")}{" "}
                      <strong className="otp-code">{demoOtp}</strong>
                    </div>
                  )}

                  <fieldset className="form-grid" disabled={busy}>
                    <label className="full">
                      {t("One-time password (OTP)")}
                      <div className="phone-input">
                        <span className="phone-prefix" aria-hidden="true">
                          <KeyRound size={16} />
                        </span>
                        <input
                          type="text"
                          inputMode="numeric"
                          pattern="\d{4,6}"
                          maxLength={6}
                          required
                          autoComplete="one-time-code"
                          placeholder={t("Enter 6-digit OTP")}
                          value={otp}
                          onChange={(event) => {
                            setOtp(event.target.value.replace(/\D/g, ""));
                            setError("");
                          }}
                        />
                      </div>
                    </label>
                  </fieldset>

                  {error && (
                    <p className="error" role="alert">
                      {error}
                    </p>
                  )}

                  <div className="actions">
                    <button className="button primary" disabled={busy}>
                      {busy ? t("Verifying…") : t("Verify & log in")}
                    </button>
                    <button
                      type="button"
                      className="button secondary"
                      disabled={busy}
                      onClick={sendOtp}
                    >
                      {t("Resend OTP")}
                    </button>
                    <button
                      type="button"
                      className="button secondary"
                      disabled={busy}
                      onClick={() => {
                        setOtpSent(false);
                        setOtp("");
                        setDemoOtp("");
                        setError("");
                      }}
                    >
                      {t("Change number")}
                    </button>
                  </div>
                </form>
              )}
            </section>
          )}
        </div>
      </main>
    </div>
  );
}
