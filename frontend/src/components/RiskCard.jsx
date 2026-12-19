import { t } from "../locale";
import { Flame } from "lucide-react";
import { number } from "../api";

export default function RiskCard({ report }) {
  const unavailable = !report || report?.status === "unavailable";
  const level =
    typeof report === "string" ? report : (report?.risk_level ?? report?.level);
  const percentage =
    report?.fire_risk_percentage ??
    (report?.fire_risk_probability != null
      ? report.fire_risk_probability * 100
      : null);
  const pillClass =
    level && /^(elevated|high)$/i.test(level)
      ? "high"
      : level && /^medium$/i.test(level)
        ? "medium"
        : "";
  const advisory = report?.advisory_message ?? report?.recommendation;
  const limitations = Array.isArray(report?.limitations)
    ? report.limitations
    : [];

  return (
    <article className="panel assessment">
      <div className="card-top">
        <span className="tile-icon warm">
          <Flame size={19} />
        </span>
        <h3>{t("Regional fire risk")}</h3>
      </div>

      {unavailable ? (
        <>
          <p>{t("Risk estimate unavailable.")}</p>
          {report?.message && <small>{report.message}</small>}
        </>
      ) : (
        <>
          <div className="tags">
            {level && (
              <span className={"pill " + pillClass}>
                {t(level)} {t("risk")}
              </span>
            )}
            {percentage != null && (
              <span className="pill neutral">{number(percentage)}%</span>
            )}
            {report?.prediction_date && (
              <span className="pill neutral">{report.prediction_date}</span>
            )}
          </div>
          <p>
            {advisory
              ? t(advisory)
              : t("Arrange collection before your field-clearing date.")}
          </p>
          <small>
            {t(
              "Regional satellite active-fire estimate from weather and coordinates, not a guarantee about an individual farm.",
            )}
          </small>
          {limitations.length > 0 && (
            <ul>
              {limitations.slice(0, 2).map((item) => (
                <li key={item}>
                  <small>{item}</small>
                </li>
              ))}
            </ul>
          )}
        </>
      )}
    </article>
  );
}
