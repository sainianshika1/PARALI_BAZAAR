import { t } from "../locale";
import { ScanLine } from "lucide-react";
import { number } from "../api";

export default function QualityCard({ report }) {
  const observations =
    report?.visual_observations ??
    report?.observations ??
    report?.visible_indicators;
  const warnings = report?.image_suitability?.warnings;
  const limitations = report?.limitations;
  const focus = report?.focus_analysis;
  const exposure = report?.exposure_analysis;
  const color = report?.color_analysis;

  return (
    <article className="panel assessment">
      <div className="card-top">
        <span className="tile-icon">
          <ScanLine size={19} />
        </span>
        <div>
          <h3>{t("Preliminary visual analysis")}</h3>
          {report?.image_suitability?.status && (
            <small>
              {t("Image suitability:")} {report.image_suitability.status}
            </small>
          )}
        </div>
      </div>

      {report ? (
        <>
          {(focus || exposure || color) && (
            <div className="tags">
              {focus?.laplacian_variance != null && (
                <span
                  className={
                    "pill " + (focus.possibly_blurry ? "medium" : "neutral")
                  }
                >
                  {focus.possibly_blurry ? t("Possibly blurry") : t("Clear focus")}{" "}
                  ({number(focus.laplacian_variance)})
                </span>
              )}
              {exposure?.mean_brightness_0_255 != null && (
                <span className="pill neutral">
                  {t("Brightness")}: {number(exposure.mean_brightness_0_255)}/255
                </span>
              )}
              {color?.mean_saturation_0_255 != null && (
                <span className="pill neutral">
                  {t("Saturation")}: {number(color.mean_saturation_0_255)}/255
                </span>
              )}
            </div>
          )}

          {Array.isArray(warnings) && warnings.length > 0 && (
            <ul>
              {warnings.map((warning) => (
                <li key={warning}>{t(warning)}</li>
              ))}
            </ul>
          )}

          {Array.isArray(observations) && observations.length > 0 ? (
            <ul>
              {observations.map((item) => (
                <li key={item}>{t(item)}</li>
              ))}
            </ul>
          ) : (
            typeof observations === "string" && <p>{observations}</p>
          )}

          {Array.isArray(limitations) && limitations.length > 0 ? (
            <small>{limitations[0]}</small>
          ) : (
            <small>
              {t(
                "Visual image measurements only. Does not measure moisture, mould, contamination, or residue grade.",
              )}
            </small>
          )}
        </>
      ) : (
        <p>{t("Add a crop photo to request a preliminary visual check.")}</p>
      )}
    </article>
  );
}
