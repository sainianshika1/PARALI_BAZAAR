import { t } from "../locale";
import { ScanLine } from "lucide-react";

export default function QualityCard({ report }) {
  const observations = report?.observations ?? report?.visible_indicators;
  return (
    <article className="panel assessment">
      <div className="card-top">
        <span className="tile-icon">
          <ScanLine size={19} />
        </span>
        <h3>{t("Photo quality check")}</h3>
      </div>
      {report ? (
        <>
          {report.grade && <strong>{t(report.grade)}</strong>}
          {Array.isArray(observations) ? (
            <ul>
              {observations.map((item) => (
                <li key={item}>{t(item)}</li>
              ))}
            </ul>
          ) : (
            typeof observations === "string" && <p>{observations}</p>
          )}
          {Array.isArray(report.compatible_industries) && (
            <p>
              {t("Suitable for:")}{" "}
              {report.compatible_industries.map(t).join(", ")}
            </p>
          )}
          <small>
            {t("Preliminary assessment. The buyer checks quality in person.")}
          </small>
        </>
      ) : (
        <p>{t("Add a crop photo to request a preliminary check.")}</p>
      )}
    </article>
  );
}
