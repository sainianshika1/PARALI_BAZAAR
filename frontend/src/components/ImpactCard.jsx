import { t } from "../locale";
import {
  Cloud,
  Flame,
  HeartPulse,
  IndianRupee,
  Sprout,
  Users,
  Wheat,
} from "lucide-react";
import { money, number } from "../api";

const burningFacts = [
  {
    icon: HeartPulse,
    tone: "warm",
    line: "Smoke makes it hard to breathe — hurts kids and elders first.",
  },
  {
    icon: Flame,
    tone: "warm",
    line: "Fire ruins your soil and dries out moisture in the field.",
  },
  {
    icon: Sprout,
    tone: "green",
    line: "Burnt fields give less crop and need more water and manure.",
  },
  {
    icon: IndianRupee,
    tone: "gold",
    line: "Sell straw instead of burning — clean air and extra cash.",
  },
];

export default function ImpactCard({ impact }) {
  const delivered =
    impact?.actual_residue_delivered_t ?? impact?.total_residue_collected;
  const earnings =
    impact?.economic_impact?.actual_gross_earnings_inr ??
    impact?.total_farmer_earnings;
  const emissionsKg = impact?.estimated_avoided_emissions_kg_co2e;
  const emissions =
    emissionsKg != null
      ? [emissionsKg, " kg CO₂e"]
      : [impact?.estimated_emissions_avoided, " t CO₂e"];

  const metrics = [
    [t("Residue collected"), delivered, " " + t("t"), Wheat],
    [t("Farmer earnings"), earnings, "", IndianRupee],
    [t("Farmers connected"), impact?.farmers_connected, "", Users],
    [t("Estimated emissions avoided"), emissions[0], emissions[1], Cloud],
  ];

  return (
    <div className="impact-wrap">
      <div className="impact-grid">
        {metrics.map(([label, value, unit, Icon]) => (
          <article className="panel metric impact-metric" key={label}>
            <span className="tile-icon">
              <Icon size={19} />
            </span>
            <strong>
              {value == null
                ? "—"
                : label === t("Farmer earnings")
                  ? money(value)
                  : number(value) + unit}
            </strong>
            <span>{label}</span>
          </article>
        ))}
      </div>

      {(impact?.assumptions ||
        (emissions[0] == null && !impact?.emissions_unavailable_reasons)) && (
        <p className="muted impact-note">
          {impact?.assumptions ??
            t(
              "An emissions estimate is unavailable. Collection and earnings reflect completed orders.",
            )}
        </p>
      )}

      <section
        className="burning-facts-box"
        aria-label={t("Why not burn parali?")}
      >
        <h3>{t("Why not burn parali?")}</h3>
        <div className="facts-stack">
          {burningFacts.map(({ icon: Icon, tone, line }) => (
            <div className={"fact-row " + tone} key={line}>
              <span className="fact-icon">
                <Icon size={18} />
              </span>
              <p>{t(line)}</p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
