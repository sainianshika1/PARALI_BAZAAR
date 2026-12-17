import { t } from "../locale";
import { Building2, MapPin, Wheat } from "lucide-react";
import { money, number } from "../api";

export default function BuyerCard({ item, role, children }) {
  const farmer = role === "farmer";
  const name = farmer
    ? (item.industry_name ?? item.owner?.industry_name)
    : (item.name ?? item.farmer_name ?? item.farmer?.name);
  const location =
    item.location ?? item.owner?.location ?? item.farmer?.location;
  return (
    <article className="panel match-card">
      <div className="card-top">
        <span className="tile-icon">
          {farmer ? <Building2 size={20} /> : <Wheat size={20} />}
        </span>
        <div>
          <h3>{name ?? (farmer ? t("Industry buyer") : t("Farmer"))}</h3>
          {location && (
            <p className="location">
              <MapPin size={14} />
              {location}
            </p>
          )}
        </div>
      </div>
      <div className="tags">
        {item.crop_type && <span className="pill">{t(item.crop_type)}</span>}
        {item.quantity != null && (
          <span className="pill neutral">
            {number(item.quantity)} {t("tonnes")}
          </span>
        )}
      </div>
      {farmer && item.price != null && (
        <p>
          <strong>{money(item.price)}</strong> {t("per tonne")}
        </p>
      )}
      {item.quality_requirements && <p>{t(item.quality_requirements)}</p>}
      {item.deadline && (
        <p>
          {t("Collection deadline:")} {item.deadline}
        </p>
      )}
      {item.reason && <p>{item.reason}</p>}
      {children}
    </article>
  );
}
