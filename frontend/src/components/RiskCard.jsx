import { t } from "../locale";
import { Flame } from "lucide-react";

export default function RiskCard({ report }) {
  const level =
    typeof report === "string" ? report : (report?.risk_level ?? report?.level);
  return (
    <article className="panel assessment">
      <div className="card-top">
        <span className="tile-icon warm">
          <Flame size={19} />
        </span>
        <h3>{t("Burning risk")}</h3>
      </div>
      {level && (
        <span
          className={
            "pill " +
            (/^(high|medium|low)$/i.test(level) ? level.toLowerCase() : "")
          }
        >
          {t(level)} {t("risk")}
        </span>
      )}
      <p>
        {t(report?.recommendation) ??
          (level
            ? t("Arrange collection before your field-clearing date.")
            : t("Run a risk check when you add a listing."))}
      </p>
    </article>
  );
}
