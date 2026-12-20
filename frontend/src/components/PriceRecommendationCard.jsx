import { useState } from "react";
import { TrendingUp } from "lucide-react";
import { api, money } from "../api";
import { t } from "../locale";

export default function PriceRecommendationCard({ listingId, askingPrice }) {
  const [result, setResult] = useState(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function loadPrice() {
    if (!listingId) return;
    setBusy(true);
    setError("");
    try {
      const data = await api.priceRecommendation(listingId);
      setResult(data);
    } catch (err) {
      setError(err.message || t("Could not load price recommendation."));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ marginTop: 10 }}>
      <button
        type="button"
        className="button secondary"
        onClick={loadPrice}
        disabled={busy}
      >
        <TrendingUp size={15} />{" "}
        {busy
          ? t("Checking price…")
          : result
            ? t("Refresh price advice")
            : t("Check suggested price")}
      </button>

      {error && (
        <p className="error" role="alert" style={{ marginTop: 8 }}>
          {error}
        </p>
      )}

      {result && (
        <div
          className="notice"
          style={{
            marginTop: 8,
            display: "block",
            lineHeight: 1.5,
          }}
        >
          {result.status === "available" &&
          result.recommended_price_per_tonne_inr != null ? (
            <>
              <p style={{ margin: 0 }}>
                <strong>{t("Suggested market price:")}</strong>{" "}
                {money(result.recommended_price_per_tonne_inr)} {t("per tonne")}
              </p>
              {askingPrice != null && (
                <p style={{ margin: "4px 0 0" }}>
                  <small>
                    {t("Your asking price stays unchanged:")}{" "}
                    <strong>{money(askingPrice)}</strong> {t("per tonne")}
                  </small>
                </p>
              )}
              {result.pricing_explanation && (
                <p style={{ margin: "6px 0 0" }}>
                  <small>{result.pricing_explanation}</small>
                </p>
              )}
            </>
          ) : (
            <p style={{ margin: 0 }}>
              <strong>{t("Suggested price unavailable:")}</strong>{" "}
              {result.unavailable_reason ||
                result.pricing_explanation ||
                t("Not enough comparable buyer offers in your district yet.")}
            </p>
          )}
          <p style={{ margin: "6px 0 0" }}>
            <small>{t("Advisory only. You decide your final asking price.")}</small>
          </p>
        </div>
      )}
    </div>
  );
}
