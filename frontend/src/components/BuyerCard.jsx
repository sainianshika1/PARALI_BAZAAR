import { t } from "../locale";
import { Building2, MapPin, Wheat } from "lucide-react";
import { money, number } from "../api";
import { cropLabel } from "./FarmerForm";
import ResidueImage from "./ResidueImage";

export default function BuyerCard({ item, role, children }) {
  const farmer = role === "farmer";
  const name = farmer
    ? (item.factory_name ?? item.industry_name ?? item.owner?.industry_name)
    : (item.name ?? item.farmer_name ?? item.farmer?.name);
  const location =
    item.location ?? item.owner?.location ?? item.farmer?.location;
  const qty = item.matched_quantity_t ?? item.quantity;
  const offeredPrice = item.offered_price_per_tonne_inr ?? item.price;
  const askingPrice = item.asking_price_per_tonne_inr;
  const deadline =
    item.collection_date ?? item.clearance_deadline ?? item.deadline;
  const reasons = Array.isArray(item.matching_reasons)
    ? item.matching_reasons
    : item.reason
      ? [item.reason]
      : [];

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
              {t(location)}
            </p>
          )}
        </div>
        {item.overall_match_score != null && (
          <span className="pill status">
            {number(item.overall_match_score)}% {t("match")}
          </span>
        )}
      </div>

      <div className="tags">
        {item.crop_type && (
          <span className="pill">{cropLabel(item.crop_type)}</span>
        )}
        {qty != null && (
          <span className="pill neutral">
            {number(qty)} {t("tonnes")}
          </span>
        )}
        {item.distance_km != null && (
          <span className="pill neutral">
            {number(item.distance_km)} {t("km")}
          </span>
        )}
        {item.demand_fulfillment_percentage != null && (
          <span className="pill neutral">
            {number(item.demand_fulfillment_percentage)}% {t("fulfilled")}
          </span>
        )}
      </div>

      {farmer && offeredPrice != null && (
        <p>
          <strong>{money(offeredPrice)}</strong> {t("per tonne")}
          {item.estimated_gross_earnings_inr != null &&
            ` · ${t("Est. gross")} ${money(item.estimated_gross_earnings_inr)}`}
        </p>
      )}

      {!farmer && askingPrice != null && (
        <p>
          {t("Asking price:")} <strong>{money(askingPrice)}</strong>{" "}
          {t("per tonne")}
          {item.price_compatibility?.asking_price_exceeds_offer && (
            <>
              {" "}
              <span className="pill high">{t("Above your offer")}</span>
            </>
          )}
        </p>
      )}

      {!farmer && item.image_reference && (
        <ResidueImage
          listingId={item.listing_id ?? item.residue_id ?? item.id}
          objectKey={item.image_reference}
          alt={cropLabel(item.crop_type)}
        />
      )}
      {item.quality_requirements && <p>{t(item.quality_requirements)}</p>}
      {deadline && (
        <p>
          {t("Collection deadline:")} {deadline}
        </p>
      )}

      {reasons.length > 0 && (
        <ul>
          {reasons.map((reason) => (
            <li key={reason}>
              <small>{reason}</small>
            </li>
          ))}
        </ul>
      )}
      {children}
    </article>
  );
}
