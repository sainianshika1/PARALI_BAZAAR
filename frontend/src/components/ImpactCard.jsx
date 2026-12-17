import { t } from "../locale";
import { Cloud, IndianRupee, Users, Wheat } from "lucide-react";
import { money, number } from "../api";

export default function ImpactCard({ impact }) {
  const metrics = [
    [t("Residue collected"), impact?.total_residue_collected, " t", Wheat],
    [t("Farmer earnings"), impact?.total_farmer_earnings, "", IndianRupee],
    [t("Farmers connected"), impact?.farmers_connected, "", Users],
    [
      t("Estimated emissions avoided"),
      impact?.estimated_emissions_avoided,
      " t CO₂e",
      Cloud,
    ],
  ];
  return (
    <>
      <div className="impact-grid">
        {metrics.map(([label, value, unit, Icon]) => (
          <article className="panel metric" key={label}>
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
      {(impact?.assumptions || impact?.estimated_emissions_avoided == null) && (
        <p className="muted">
          {impact?.assumptions ??
            t(
              "An emissions estimate is unavailable. Collection and earnings reflect completed orders.",
            )}
        </p>
      )}
    </>
  );
}
