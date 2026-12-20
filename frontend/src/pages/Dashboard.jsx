import { language, t } from "../locale";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Coins,
  Compass,
  Leaf,
  MapPin,
  MoreHorizontal,
  Plus,
  SlidersHorizontal,
  Tag,
  Wheat,
  X,
} from "lucide-react";
import Navbar from "../components/Navbar";
import FarmerForm, {
  ProfileForm,
  cropLabel,
  crops,
} from "../components/FarmerForm";
import OwnerForm from "../components/OwnerForm";
import BuyerCard from "../components/BuyerCard";
import QualityCard from "../components/QualityCard";
import PriceRecommendationCard from "../components/PriceRecommendationCard";
import ResidueImage from "../components/ResidueImage";
import RiskCard from "../components/RiskCard";
import OrderCard from "../components/OrderCard";
import ImpactCard from "../components/ImpactCard";
import BankAccountCard from "../components/BankAccountCard";
import LoginView from "../components/LoginView";
import { api, demo, getState, money, number, readOrders } from "../api";

const sameId = (a, b) => a != null && b != null && String(a) === String(b);

function haversineKm(lat1, lon1, lat2, lon2) {
  const toRad = (deg) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 6371.0088 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function OfferForm({ ownerId, match, listings, onSave }) {
  const requirements = listings.filter(
    (item) => item.crop_type === match.crop_type,
  );
  const [id, setId] = useState(requirements[0]?.id);
  const selected = requirements.find((item) => sameId(item.id, id));
  const [quantity, setQuantity] = useState("");
  const [price, setPrice] = useState(selected?.price ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const residueId = match.listing_id ?? match.residue_id ?? match.residue?.id;
  const limit = Math.min(
    Number(match.matched_quantity_t ?? match.available_quantity_t ?? match.quantity) || Infinity,
    selected?.quantity ?? Infinity,
  );
  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api.offer({
        owner_id: ownerId,
        residue_id: residueId,
        requirement_id: selected.id,
        offered_quantity_t: Number(quantity),
        offered_price_per_tonne_inr: Number(price),
      });
      onSave();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  }
  if (!selected || residueId == null)
    return (
      <p className="muted">
        {t(
          "A matching requirement and residue listing are needed to send an offer.",
        )}
      </p>
    );
  return (
    <details className="offer">
      <summary>{t("Make an offer")}</summary>
      <form className="form" onSubmit={submit}>
        <fieldset className="form-grid" disabled={busy}>
          <label className="full">
            {t("Your requirement")}
            <select
              value={id}
              onChange={(event) => {
                setId(event.target.value);
                setPrice(
                  requirements.find((item) =>
                    sameId(item.id, event.target.value),
                  )?.price ?? "",
                );
              }}
            >
              {requirements.map((item) => (
                <option key={item.id} value={item.id}>
                  {cropLabel(item.crop_type)} {t("·")} {item.quantity}{" "}
                  {t("tonnes")}
                  {item.deadline ? " · " + item.deadline : ""}
                </option>
              ))}
            </select>
          </label>
          <label>
            {t("Tonnes")}
            <input
              required
              type="number"
              min="0.01"
              max={limit}
              step="any"
              value={quantity}
              onChange={(event) => setQuantity(event.target.value)}
            />
          </label>
          <label>
            {t("Price per tonne (₹)")}
            <input
              required
              type="number"
              min="0.01"
              step="any"
              value={price}
              onChange={(event) => setPrice(event.target.value)}
            />
          </label>
        </fieldset>
        {Number(quantity) > 0 && Number(price) > 0 && (
          <p>
            {t("Offer total")} <strong>{money(quantity * price)}</strong>
          </p>
        )}
        {error && (
          <p className="error" role="alert">
            {error}
          </p>
        )}
        <button className="button primary" disabled={busy}>
          {busy ? t("Sending…") : t("Send purchase offer")}
        </button>
      </form>
    </details>
  );
}

function FarmSketch() {
  return (
    <svg
      className="farm-sketch"
      viewBox="0 0 360 190"
      fill="none"
      aria-hidden="true"
    >
      {/* Clouds */}
      <path
        d="M250 38 C258 28, 274 28, 282 36 C290 26, 308 28, 314 38"
        stroke="#b54d1b"
        strokeWidth="1.6"
        strokeLinecap="round"
        opacity="0.7"
      />
      <path
        d="M268 48 C274 42, 286 42, 294 48 C302 42, 314 44, 322 48"
        stroke="#b54d1b"
        strokeWidth="1.3"
        strokeLinecap="round"
        opacity="0.5"
      />
      {/* Rolling hills */}
      <path
        d="M8 148 Q120 92 250 96 Q310 98 356 80"
        stroke="#b54d1b"
        strokeWidth="1.8"
        strokeLinecap="round"
      />
      <path
        d="M22 162 Q135 108 265 112 Q318 114 356 102"
        stroke="#b54d1b"
        strokeWidth="1.4"
        strokeDasharray="6 4"
        opacity="0.75"
      />
      <path
        d="M12 176 Q140 128 280 132 Q325 134 356 124"
        stroke="#b54d1b"
        strokeWidth="1.4"
        opacity="0.65"
      />
      {/* Furrow hatching */}
      <path
        d="M52 176 L88 142 M82 176 L118 136 M112 178 L148 132 M148 178 L182 132 M186 178 L216 138 M224 178 L252 142 M262 178 L286 146 M298 178 L322 148 M328 176 L348 152"
        stroke="#b54d1b"
        strokeWidth="1.3"
        strokeLinecap="round"
        opacity="0.55"
      />
      {/* Tree */}
      <path
        d="M174 106 V70 M174 82 L162 72 M174 78 L186 68"
        stroke="#8d3f19"
        strokeWidth="2.2"
        strokeLinecap="round"
      />
      <circle cx="160" cy="64" r="14" stroke="#b54d1b" strokeWidth="1.6" />
      <circle cx="176" cy="54" r="16" stroke="#b54d1b" strokeWidth="1.6" />
      <circle cx="192" cy="65" r="12" stroke="#b54d1b" strokeWidth="1.6" />
      <circle cx="136" cy="86" r="10" stroke="#b54d1b" strokeWidth="1.4" />
      <path d="M136 96 V108" stroke="#8d3f19" strokeWidth="1.6" />
      {/* Farmhouse */}
      <path
        d="M276 96 V76 L298 64 L320 76 V96 Z"
        fill="#fffcf5"
        stroke="#b54d1b"
        strokeWidth="1.8"
        strokeLinejoin="round"
      />
      <path
        d="M272 78 L298 62 L324 78"
        stroke="#8d3f19"
        strokeWidth="2"
        strokeLinecap="round"
      />
      <rect x="292" y="83" width="10" height="13" stroke="#b54d1b" strokeWidth="1.5" />
      <rect x="281" y="80" width="7" height="7" stroke="#b54d1b" strokeWidth="1.3" />
      <rect x="307" y="80" width="7" height="7" stroke="#b54d1b" strokeWidth="1.3" />
      {/* Tractor line art */}
      <g transform="translate(202, 108)">
        <path
          d="M12 28 H58 L62 42 H10 Z"
          fill="#fffcf5"
          stroke="#b54d1b"
          strokeWidth="2"
          strokeLinejoin="round"
        />
        <path d="M22 28 V14 H36" stroke="#b54d1b" strokeWidth="2" strokeLinecap="round" />
        <path d="M52 28 V12 L56 8" stroke="#8d3f19" strokeWidth="2.2" strokeLinecap="round" />
        <circle cx="24" cy="44" r="15" fill="#fffcf5" stroke="#b54d1b" strokeWidth="2.4" />
        <circle cx="24" cy="44" r="7" stroke="#b54d1b" strokeWidth="1.6" />
        <circle cx="62" cy="49" r="9" fill="#fffcf5" stroke="#b54d1b" strokeWidth="2.2" />
        <circle cx="62" cy="49" r="3.5" stroke="#b54d1b" strokeWidth="1.4" />
        {/* Farmer silhouette */}
        <circle cx="40" cy="18" r="4.2" fill="#fffcf5" stroke="#b54d1b" strokeWidth="1.6" />
        <path d="M36 28 L38 22 H42 L44 28" stroke="#b54d1b" strokeWidth="1.6" />
      </g>
    </svg>
  );
}

function FieldBorderSketch() {
  return (
    <svg
      className="field-border-sketch"
      viewBox="0 0 900 72"
      preserveAspectRatio="none"
      fill="none"
      aria-hidden="true"
    >
      <path
        d="M0 62 Q220 26 450 52 Q680 26 900 62"
        stroke="#b54d1b"
        strokeWidth="1.6"
        opacity="0.7"
      />
      <path
        d="M40 70 Q250 38 450 62 Q650 38 860 70"
        stroke="#b54d1b"
        strokeWidth="1.2"
        strokeDasharray="7 5"
        opacity="0.55"
      />
      <g stroke="#b54d1b" strokeWidth="1.5" strokeLinecap="round" opacity="0.65">
        <path d="M36 66 L26 24 M30 42 L20 34 M34 50 L44 40" />
        <path d="M84 68 L78 30 M80 46 L70 38 M82 54 L92 46" />
        <path d="M864 66 L874 24 M870 42 L880 34 M866 50 L856 40" />
        <path d="M816 68 L822 30 M820 46 L830 38 M818 54 L808 46" />
      </g>
    </svg>
  );
}

function Empty({ title, children }) {
  return (
    <div className="panel empty">
      <span className="tile-icon">
        <Leaf size={22} />
      </span>
      <h3>{title}</h3>
      {children}
    </div>
  );
}

export default function Dashboard({ role }) {
  const farmer = role === "farmer";
  const [state, setState] = useState(getState);
  const [tab, setTab] = useState("overview");
  const [mode, setMode] = useState(null);
  const [version, setVersion] = useState(0);
  const [notice, setNotice] = useState("");
  const [matches, setMatches] = useState(null);
  const [impact, setImpact] = useState(null);
  const [dataError, setDataError] = useState("");
  const [orderError, setOrderError] = useState("");
  const [syncing, setSyncing] = useState(false);
  const [tip, setTip] = useState("");
  const [tipBusy, setTipBusy] = useState(false);
  const [tipError, setTipError] = useState("");
  const [cropFilter, setCropFilter] = useState("");
  const [locationQuery, setLocationQuery] = useState("");
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [minQty, setMinQty] = useState("");
  const [maxDistance, setMaxDistance] = useState("");
  const [sortBy, setSortBy] = useState("best");
  const [userCoords, setUserCoords] = useState(null);
  const [locBusy, setLocBusy] = useState(false);
  const [locMsg, setLocMsg] = useState("");
  const [remoteProfile, setRemoteProfile] = useState(null);
  const sessionId = state.session?.[role];
  const localProfile =
    sessionId != null
      ? (farmer ? state.farmers : state.owners).find((item) =>
          sameId(item.id, sessionId),
        )
      : null;
  const profile =
    remoteProfile && sameId(remoteProfile.id, localProfile?.id)
      ? remoteProfile
      : localProfile;
  const profileId = profile?.id;
  const listings = (farmer ? state.residues : state.requirements).filter(
    (item) => sameId(item[role + "_id"], profileId),
  );
  const orders = state.orders.filter(
    (order) =>
      profileId != null &&
      (sameId(order[role + "_id"], profileId) ||
        listings.some((item) =>
          sameId(item.id, order[farmer ? "residue_id" : "requirement_id"]),
        )),
  );
  const pending = orders.filter((order) =>
    ["pending", "offered"].includes(order.status?.toLowerCase()),
  );
  const quantity = listings.reduce(
    (sum, item) => sum + Number(item.available_quantity_t ?? item.quantity ?? 0),
    0,
  );
  const total = orders
    .filter((order) =>
      ["accepted", "completed"].includes(order.status?.toLowerCase()),
    )
    .reduce((sum, item) => {
      const qty =
        item.actual_quantity_delivered_t ??
        item.offered_quantity_t ??
        item.accepted_quantity ??
        0;
      const unitPrice =
        item.agreed_price_per_tonne_inr ??
        item.offered_price_per_tonne_inr ??
        item.offered_price ??
        0;
      return sum + Number(qty) * Number(unitPrice);
    }, 0);
  const latest = listings.at(-1);
  const listingLabel = farmer ? t("Add crop residue") : t("Post requirement");
  const name = farmer ? profile?.name : profile?.industry_name;

  useEffect(() => {
    function sync() {
      setState(getState());
    }
    window.addEventListener("storage", sync);
    window.addEventListener("focus", sync);
    return () => {
      window.removeEventListener("storage", sync);
      window.removeEventListener("focus", sync);
    };
  }, []);

  useEffect(() => {
    if (!farmer || !profileId || demo) return;
    let current = true;
    api
      .farmer(profileId)
      .then((result) => {
        if (current && result) setRemoteProfile({ ...result, id: profileId });
      })
      .catch(() => {});
    return () => {
      current = false;
    };
  }, [farmer, profileId]);

  useEffect(() => {
    let current = true;
    setDataError("");
    if (tab === "matches" && profileId != null) {
      setMatches(null);
      api
        .matches(role, profileId)
        .then((result) => {
          if (current) setMatches(result);
        })
        .catch((error) => {
          if (current) setDataError(error.message);
        });
    }
    if (tab === "impact") {
      setImpact(null);
      api
        .impact()
        .then((result) => {
          if (current) setImpact(result);
        })
        .catch((error) => {
          if (current) setDataError(error.message);
        });
    }
    return () => {
      current = false;
    };
  }, [role, tab, profileId, version]);

  useEffect(() => {
    if (demo || tab !== "orders" || profileId == null) return;
    let current = true;
    setOrderError("");
    setSyncing(true);
    readOrders(role, profileId)
      .then(() => {
        if (current) setState(getState());
      })
      .catch(() => {
        if (current)
          setOrderError(
            t("Could not sync orders. Showing orders saved in this browser."),
          );
      })
      .finally(() => {
        if (current) setSyncing(false);
      });
    return () => {
      current = false;
    };
  }, [role, tab, profileId, version]);

  function select(next) {
    setTab(next);
    setMode(null);
    setNotice("");
    window.scrollTo(0, 0);
  }
  function open() {
    setNotice("");
    setMode(profile ? "listing" : "profile");
    window.scrollTo(0, 0);
  }
  function refresh(message, destination) {
    setState(getState());
    if (destination) select(destination);
    setNotice(message);
    setVersion((value) => value + 1);
  }
  useEffect(() => {
    if (demo || !farmer || !profileId) return undefined;
    let active = true;
    fetch(
      `${import.meta.env.VITE_API_URL.trim().replace(/\/+$/, "")}/farmers/${encodeURIComponent(profileId)}/residue`,
    )
      .then((res) => (res.ok ? res.json() : null))
      .then((data) => {
        if (!active || !Array.isArray(data?.items)) return;
        const byId = new Map(
          data.items.map((row) => [String(row.id), row]),
        );
        setState((prev) => {
          const merged = (prev.residues || []).map((item) => {
            const remote = byId.get(String(item.id));
            if (remote?.image_reference && item.image_reference !== remote.image_reference) {
              return { ...item, image_reference: remote.image_reference };
            }
            return item;
          });
          return { ...prev, residues: merged };
        });
      })
      .catch(() => {});
    return () => {
      active = false;
    };
  }, [farmer, profileId, version]);

  async function recommend() {
    setTipBusy(true);
    setTipError("");
    try {
      const result = await api.recommend({
        role,
        language,
        [role + "_id"]: profileId,
        ...(latest
          ? { [farmer ? "residue_id" : "requirement_id"]: latest.id }
          : {}),
      });
      const recommendation = result?.recommendation ?? result?.advice ?? result;
      if (typeof recommendation !== "string")
        throw new Error(t("The API did not return recommendation text."));
      setTip(recommendation);
    } catch (error) {
      setTipError(error.message);
    } finally {
      setTipBusy(false);
    }
  }

  function handleLogout() {
    api.logout(role);
    setRemoteProfile(null);
    setMatches(null);
    setNotice("");
    setTab("overview");
    setMode(null);
    setState(getState());
  }

  if (!profile) {
    return (
      <LoginView
        initialRole={role}
        onSuccess={() => {
          setState(getState());
          setNotice("");
          setVersion((value) => value + 1);
        }}
      />
    );
  }

  function useMatchLocation() {
    if (!navigator.geolocation) {
      setLocMsg(t("Geolocation is not supported on this device."));
      return;
    }
    setLocBusy(true);
    setLocMsg(t("Getting location…"));
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setUserCoords({
          latitude: pos.coords.latitude,
          longitude: pos.coords.longitude,
        });
        setSortBy("nearest");
        setLocBusy(false);
        setLocMsg(t("Showing distance from your current location."));
      },
      () => {
        setLocBusy(false);
        setLocMsg(
          t("Could not get location. You can still type a district or city."),
        );
      },
      { timeout: 10000 },
    );
  }

  function clearFilters() {
    setCropFilter("");
    setLocationQuery("");
    setMinPrice("");
    setMaxPrice("");
    setMinQty("");
    setMaxDistance("");
    setSortBy("best");
    setLocMsg("");
  }

  const refCoords =
    userCoords ??
    (latest?.latitude != null && latest?.longitude != null
      ? { latitude: Number(latest.latitude), longitude: Number(latest.longitude) }
      : null);

  const enrichedMatches = (matches ?? []).map((item) => {
    const computedDistance =
      item.distance_km != null
        ? Number(item.distance_km)
        : refCoords && item.latitude != null && item.longitude != null
          ? Number(
              haversineKm(
                refCoords.latitude,
                refCoords.longitude,
                Number(item.latitude),
                Number(item.longitude),
              ).toFixed(1),
            )
          : null;
    return computedDistance != null
      ? { ...item, distance_km: computedDistance }
      : item;
  });

  const filteredMatches = enrichedMatches
    .filter((item) => {
      if (cropFilter && item.crop_type !== cropFilter) return false;
      if (locationQuery.trim()) {
        const needle = locationQuery.trim().toLowerCase();
        const haystack = [
          item.location,
          item.district,
          item.state,
          item.owner?.location,
          item.farmer?.location,
          item.factory_name,
          item.industry_name,
          item.name,
        ]
          .filter(Boolean)
          .join(" ")
          .toLowerCase();
        if (!haystack.includes(needle)) return false;
      }
      const itemPrice = farmer
        ? (item.offered_price_per_tonne_inr ?? item.price)
        : (item.asking_price_per_tonne_inr ?? item.price);
      if (minPrice !== "" && (itemPrice == null || Number(itemPrice) < Number(minPrice)))
        return false;
      if (maxPrice !== "" && (itemPrice == null || Number(itemPrice) > Number(maxPrice)))
        return false;
      const itemQty =
        item.matched_quantity_t ?? item.available_quantity_t ?? item.quantity;
      if (minQty !== "" && (itemQty == null || Number(itemQty) < Number(minQty)))
        return false;
      if (
        maxDistance !== "" &&
        (item.distance_km == null ||
          Number(item.distance_km) > Number(maxDistance))
      )
        return false;
      return true;
    })
    .sort((a, b) => {
      const priceA = Number(
        (farmer
          ? (a.offered_price_per_tonne_inr ?? a.price)
          : (a.asking_price_per_tonne_inr ?? a.price)) ?? 0,
      );
      const priceB = Number(
        (farmer
          ? (b.offered_price_per_tonne_inr ?? b.price)
          : (b.asking_price_per_tonne_inr ?? b.price)) ?? 0,
      );
      const qtyA = Number(
        a.matched_quantity_t ?? a.available_quantity_t ?? a.quantity ?? 0,
      );
      const qtyB = Number(
        b.matched_quantity_t ?? b.available_quantity_t ?? b.quantity ?? 0,
      );
      if (sortBy === "nearest")
        return (a.distance_km ?? Infinity) - (b.distance_km ?? Infinity);
      if (sortBy === "price_desc") return priceB - priceA;
      if (sortBy === "price_asc") return priceA - priceB;
      if (sortBy === "qty_desc") return qtyB - qtyA;
      return (b.overall_match_score ?? 0) - (a.overall_match_score ?? 0);
    });

  const hasActiveFilters = Boolean(
    cropFilter ||
      locationQuery.trim() ||
      minPrice !== "" ||
      maxPrice !== "" ||
      minQty !== "" ||
      maxDistance !== "" ||
      sortBy !== "best",
  );

  const tabs = {
    overview: t("Overview"),
    listings: farmer ? t("My listings") : t("My requirements"),
    matches: farmer ? t("Find buyers") : t("Find farmers"),
    orders: t("Offers & orders"),
    payments: t("Payments"),
    impact: t("Environmental impact"),
  };
  return (
    <div className="app-shell">
      <Navbar
        role={role}
        tab={tab}
        select={select}
        onLogout={handleLogout}
        userName={name}
      />
      <main id="main" className="dashboard" data-mode={mode ? "form" : tab}>
        <div className="dash-content">
          {notice && (
            <div className="notice" role="status">
              {notice}
            </div>
          )}
          {mode ? (
            <>
              <button
                className="button secondary back"
                onClick={() => setMode(null)}
              >
                <X size={16} /> {t("Close form")}
              </button>
              {mode === "profile" ? (
                <ProfileForm
                  role={role}
                  onSave={() => {
                    setState(getState());
                    setMode("listing");
                    setNotice(
                      t("Profile created. You can now add your first") +
                        " " +
                        t(farmer ? "listing." : "requirement."),
                    );
                  }}
                />
              ) : farmer ? (
                <FarmerForm
                  farmerId={profileId}
                  profile={profile}
                  onSave={() =>
                    refresh(t("Crop residue listing saved."), "listings")
                  }
                />
              ) : (
                <OwnerForm
                  ownerId={profileId}
                  onSave={() =>
                    refresh(t("Biomass requirement posted."), "listings")
                  }
                />
              )}
            </>
          ) : (
            <>
              {tab === "overview" ? (
                <>
                  <section className="dashboard-hero">
                    <div className="hero-copy">
                      <span className="hero-eyebrow">
                        {farmer
                          ? t("FARMER WORKSPACE")
                          : t("INDUSTRY WORKSPACE")}
                      </span>
                      <h1>
                        {name
                          ? farmer
                            ? name.split(" ")[0] + t("’s farm")
                            : name
                          : farmer
                            ? t("Sell your crop residue")
                            : t("Source biomass")}
                      </h1>
                      <p>
                        {farmer
                          ? t(
                              "List your straw, check offers, and find buyers for your crop.",
                            )
                          : t(
                              "Tell farmers what crop and quantity you need, then send a purchase offer.",
                            )}
                      </p>
                      <div className="actions">
                        <button className="button primary" onClick={open}>
                          <Plus size={19} />{" "}
                          {profile ? listingLabel : t("Create your profile")}
                        </button>
                      </div>
                    </div>
                    <div className="hero-media">
                      <img
                        src={farmer ? "/harvest.jpg" : "/bale.jpg"}
                        alt={
                          farmer
                            ? t("Harvested crop field")
                            : t("Stacked crop residue bales")
                        }
                      />
                      <span className="hero-media-tag">
                        {farmer ? t("Direct farm-to-buyer") : t("Clean biomass supply")}
                      </span>
                    </div>
                  </section>
                  <div className="three-col overview-stats">
                    <article className="panel metric">
                      <span className="metric-icon">
                        <Wheat size={21} strokeWidth={1.7} />
                      </span>
                      <strong>
                        {number(quantity)} {t("t")}
                      </strong>
                      <span>
                        {farmer ? t("Residue listed") : t("Biomass requested")}
                      </span>
                    </article>
                    <article className="panel metric">
                      <span className="metric-icon warm">
                        <Tag size={20} strokeWidth={1.7} />
                      </span>
                      <strong>{pending.length}</strong>
                      <span>{t("Pending offers")}</span>
                    </article>
                    <article className="panel metric">
                      <span className="metric-icon">
                        <Coins size={20} strokeWidth={1.7} />
                      </span>
                      <strong>{money(total)}</strong>
                      <span>
                        {farmer
                          ? t("Accepted offer value")
                          : t("Accepted purchase value")}
                      </span>
                    </article>
                  </div>
                  <section className="journal-table-section">
                    <div className="section-heading">
                      <h2>
                        {farmer ? t("My crop listings") : t("My requirements")}
                      </h2>
                      <button
                        type="button"
                        className="button secondary"
                        onClick={() => select("listings")}
                      >
                        {t("View all")} <ArrowRight size={15} />
                      </button>
                    </div>
                    {listings.length ? (
                      <div className="panel journal-table-wrap">
                        <table className="journal-table">
                          <thead>
                            <tr>
                              <th>
                                {farmer ? t("Crop residue") : t("Requirement")}
                              </th>
                              <th>{t("Quantity")}</th>
                              <th>{t("Status")}</th>
                              <th className="actions-col">{t("Actions")}</th>
                            </tr>
                          </thead>
                          <tbody>
                            {[...listings].reverse().slice(0, 5).map((item) => (
                              <tr key={item.id} data-crop={item.crop_type}>
                                <td className="crop-cell">
                                  <div className="crop-cell-inner">
                                    <span className="crop-badge">
                                      <Wheat size={20} className="crop-icon" />
                                    </span>
                                    <div className="crop-meta">
                                      <span className="crop-title">
                                        {cropLabel(item.crop_type)}{" "}
                                        {farmer ? t("straw") : ""}
                                      </span>
                                      <span className="crop-sub">
                                        {farmer
                                          ? [
                                              item.harvest_date
                                                ? `${t("Harvested")} ${item.harvest_date}`
                                                : null,
                                              item.storage_conditions
                                                ? t(item.storage_conditions)
                                                : null,
                                            ]
                                              .filter(Boolean)
                                              .join(" · ")
                                          : [
                                              item.price != null
                                                ? `${money(item.price)} ${t("per tonne")}`
                                                : null,
                                              item.deadline
                                                ? `${t("Collection deadline")} ${item.deadline}`
                                                : null,
                                            ]
                                              .filter(Boolean)
                                              .join(" · ")}
                                      </span>
                                    </div>
                                  </div>
                                </td>
                                <td className="qty-cell">
                                  {number(
                                    item.available_quantity_t ?? item.quantity,
                                  )}{" "}
                                  {t("tonnes")}
                                </td>
                                <td>
                                  <span className="pill listed">
                                    {farmer ? t("Listed") : t("Active")}
                                  </span>
                                </td>
                                <td className="actions-col">
                                  <button
                                    type="button"
                                    className="row-action-btn"
                                    aria-label={t("View details")}
                                    onClick={() => select("listings")}
                                  >
                                    <MoreHorizontal size={18} />
                                    <span>{t("Open")}</span>
                                  </button>
                                </td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <Empty
                        title={
                          farmer
                            ? t("No crop residue listed yet")
                            : t("No requirements posted yet")
                        }
                      >
                        <button className="button primary" onClick={open}>
                          <Plus size={17} /> {listingLabel}
                        </button>
                      </Empty>
                    )}
                  </section>
                  {farmer && (
                    <div className="two-col">
                      <QualityCard report={latest?.quality_report} />
                      <RiskCard report={latest?.risk} />
                    </div>
                  )}
                </>
              ) : (
                <div className="section-heading page-heading">
                  <div>
                    <h1>{tabs[tab]}</h1>
                    <p>
                      {
                        {
                          listings: farmer
                            ? t("Manage the crop residue you have listed.")
                            : t(
                                "See the biomass requirements you have posted.",
                              ),
                          matches: farmer
                            ? t(
                                "Discover buyers whose requirements match your crop.",
                              )
                            : t(
                                "Find available residue that matches your requirements.",
                              ),
                          orders: t(
                            "Review purchase offers and follow their progress.",
                          ),
                          payments: farmer
                            ? t(
                                "Link your bank account and track simulated payouts.",
                              )
                            : t(
                                "Review simulated buyer payments and payout history.",
                              ),
                          impact: t(
                            "Results from completed and verified orders.",
                          ),
                        }[tab]
                      }
                    </p>
                  </div>
                  {tab === "listings" && (
                    <button className="button primary" onClick={open}>
                      <Plus size={18} />{" "}
                      {profile ? listingLabel : t("Create your profile")}
                    </button>
                  )}
                </div>
              )}
              {tab === "listings" &&
                (listings.length ? (
                  <div className="two-col">
                    {[...listings].reverse().map((item) => (
                      <article className="panel listing" key={item.id}>
                        <div className="card-top">
                          <span className="tile-icon">
                            <Wheat size={20} />
                          </span>
                          <h3>
                            {cropLabel(item.crop_type)}{" "}
                            {t(farmer ? "residue" : "requirement")}
                          </h3>
                          <span className="pill status">
                            {number(item.available_quantity_t ?? item.quantity)}{" "}
                            {t("t")}
                          </span>
                        </div>
                        {farmer ? (
                          <>
                            {(item.district || item.state) && (
                              <p className="location">
                                <MapPin size={14} />
                                {[item.district, item.state]
                                  .filter(Boolean)
                                  .map((part) => t(part))
                                  .join(", ")}
                              </p>
                            )}
                            <p>
                              {t("Harvested")} {item.harvest_date} {t("·")}{" "}
                              {t(item.storage_conditions)}
                            </p>
                            {(item.land_area_ha ?? item.area_ha) != null && (
                              <p>
                                {t("Land area:")}{" "}
                                {number(item.land_area_ha ?? item.area_ha)}{" "}
                                {t("ha")}
                              </p>
                            )}
                            {item.asking_price_per_tonne_inr != null && (
                              <p>
                                {t("Asking price:")}{" "}
                                <strong>
                                  {money(item.asking_price_per_tonne_inr)}
                                </strong>{" "}
                                {t("per tonne")}
                              </p>
                            )}
                            <PriceRecommendationCard
                              listingId={item.id}
                              askingPrice={item.asking_price_per_tonne_inr}
                            />
                            {item.estimated_generated_residue_t != null && (
                              <p>
                                {t("Estimated gross residue:")}{" "}
                                {number(item.estimated_generated_residue_t)}{" "}
                                {t("t")}
                              </p>
                            )}
                            {item.field_clearing_deadline && (
                              <p>
                                {t("Clear by")} {item.field_clearing_deadline}
                              </p>
                            )}
                            {item.image_reference && (
                              <ResidueImage
                                listingId={item.id}
                                objectKey={item.image_reference}
                                alt={cropLabel(item.crop_type)}
                              />
                            )}
                            {(item.quality_report || item.risk) && (
                              <details>
                                <summary>{t("View assessment")}</summary>
                                <QualityCard report={item.quality_report} />
                                <RiskCard report={item.risk} />
                              </details>
                            )}
                          </>
                        ) : (
                          <>
                            <p>
                              {money(item.price)} {t("per tonne")}{" "}
                              {item.deadline &&
                                "· " +
                                  t("Collection deadline") +
                                  " " +
                                  item.deadline}
                            </p>
                            <p>{t(item.quality_requirements)}</p>
                          </>
                        )}
                      </article>
                    ))}
                  </div>
                ) : (
                  <Empty
                    title={
                      farmer
                        ? t("No crop residue listed yet")
                        : t("No requirements posted yet")
                    }
                  >
                    <p>{t("Use the button above to get started.")}</p>
                  </Empty>
                ))}
              {tab === "matches" &&
                (dataError ? (
                  <div className="error" role="alert">
                    {dataError}{" "}
                    <button
                      className="button secondary"
                      onClick={() => setVersion((value) => value + 1)}
                    >
                      {t("Retry")}
                    </button>
                  </div>
                ) : profileId == null ? (
                  <Empty title={t("Create a profile to find matches")}>
                    <button className="button primary" onClick={open}>
                      {t("Create your profile")}
                    </button>
                  </Empty>
                ) : matches === null ? (
                  <p role="status">{t("Finding matches…")}</p>
                ) : matches.length ? (
                  <>
                    <section
                      className="panel filter-bar"
                      aria-label={t("Filter matches")}
                    >
                      <div className="filter-top">
                        <span className="filter-title">
                          <SlidersHorizontal size={17} />
                          {t("Filter & locate")}
                        </span>
                        <div className="filter-top-actions">
                          <button
                            type="button"
                            className="button secondary"
                            disabled={locBusy}
                            onClick={useMatchLocation}
                          >
                            <MapPin size={16} />
                            {locBusy
                              ? t("Locating…")
                              : userCoords
                                ? t("Update my location")
                                : t("Near me")}
                          </button>
                          {hasActiveFilters && (
                            <button
                              type="button"
                              className="button secondary"
                              onClick={clearFilters}
                            >
                              <X size={16} /> {t("Clear filters")}
                            </button>
                          )}
                        </div>
                      </div>
                      <div className="filter-grid">
                        <label>
                          {t("Crop type")}
                          <select
                            value={cropFilter}
                            onChange={(e) => setCropFilter(e.target.value)}
                          >
                            <option value="">{t("All crops")}</option>
                            {crops.map(([value, label]) => (
                              <option key={value} value={value}>
                                {t(label)}
                              </option>
                            ))}
                          </select>
                        </label>
                        <label>
                          {t("Location")}
                          <input
                            type="search"
                            placeholder={t("District, city, or state")}
                            value={locationQuery}
                            onChange={(e) => setLocationQuery(e.target.value)}
                          />
                        </label>
                        <label>
                          {t("Max distance")}
                          <select
                            value={maxDistance}
                            onChange={(e) => setMaxDistance(e.target.value)}
                          >
                            <option value="">{t("Any distance")}</option>
                            <option value="25">{t("Within 25 km")}</option>
                            <option value="50">{t("Within 50 km")}</option>
                            <option value="100">{t("Within 100 km")}</option>
                            <option value="250">{t("Within 250 km")}</option>
                          </select>
                        </label>
                        <label>
                          {t("Min price (₹/t)")}
                          <input
                            type="number"
                            min="0"
                            step="any"
                            placeholder={t("e.g. 1500")}
                            value={minPrice}
                            onChange={(e) => setMinPrice(e.target.value)}
                          />
                        </label>
                        <label>
                          {t("Max price (₹/t)")}
                          <input
                            type="number"
                            min="0"
                            step="any"
                            placeholder={t("e.g. 2500")}
                            value={maxPrice}
                            onChange={(e) => setMaxPrice(e.target.value)}
                          />
                        </label>
                        <label>
                          {t("Min quantity (t)")}
                          <input
                            type="number"
                            min="0"
                            step="any"
                            placeholder={t("e.g. 10")}
                            value={minQty}
                            onChange={(e) => setMinQty(e.target.value)}
                          />
                        </label>
                        <label>
                          {t("Sort by")}
                          <select
                            value={sortBy}
                            onChange={(e) => setSortBy(e.target.value)}
                          >
                            <option value="best">{t("Best match")}</option>
                            <option value="nearest">{t("Nearest first")}</option>
                            <option value="price_desc">
                              {t("Highest price")}
                            </option>
                            <option value="price_asc">
                              {t("Lowest price")}
                            </option>
                            <option value="qty_desc">
                              {t("Highest quantity")}
                            </option>
                          </select>
                        </label>
                      </div>
                      <div className="filter-meta">
                        <span>
                          {t("Showing")} <strong>{filteredMatches.length}</strong>{" "}
                          {t("of")} {matches.length} {t("matches")}
                        </span>
                        {locMsg && <small>{locMsg}</small>}
                      </div>
                    </section>
                    {filteredMatches.length ? (
                      <div className="two-col">
                        {filteredMatches.map((item, index) => (
                          <BuyerCard
                            key={
                              item.residue_id ??
                              item.requirement_id ??
                              item.id ??
                              index
                            }
                            item={item}
                            role={role}
                          >
                            {!farmer && (
                              <OfferForm
                                ownerId={profileId}
                                match={item}
                                listings={listings}
                                onSave={() =>
                                  refresh(t("Purchase offer sent."), "orders")
                                }
                              />
                            )}
                          </BuyerCard>
                        ))}
                      </div>
                    ) : (
                      <Empty title={t("No matches fit your filters")}>
                        <p>
                          {t(
                            "Try widening your price, quantity, distance, or crop filter.",
                          )}
                        </p>
                        <button
                          type="button"
                          className="button secondary"
                          onClick={clearFilters}
                        >
                          {t("Clear filters")}
                        </button>
                      </Empty>
                    )}
                  </>
                ) : (
                  <Empty title={t("No matches yet")}>
                    <p>
                      {listings.length
                        ? t("Check again when more participants join.")
                        : t(
                            "Add your first listing or requirement to find matches.",
                          )}
                    </p>
                    {!listings.length && (
                      <button className="button primary" onClick={open}>
                        {listingLabel}
                      </button>
                    )}
                  </Empty>
                ))}
              {tab === "orders" && (
                <>
                  {orderError && (
                    <p className="error" role="status">
                      {orderError}{" "}
                      <button
                        className="button secondary"
                        onClick={() => setVersion((value) => value + 1)}
                      >
                        {t("Retry")}
                      </button>
                    </p>
                  )}
                  {syncing && <p role="status">{t("Syncing orders…")}</p>}
                  {orders.length ? (
                    <div className="two-col">
                      {[...orders].reverse().map((order) => {
                        const residue = state.residues.find((item) =>
                          sameId(item.id, order.residue_id),
                        );
                        const requirement = state.requirements.find((item) =>
                          sameId(item.id, order.requirement_id),
                        );
                        const partner = farmer
                          ? state.owners.find((item) =>
                              sameId(item.id, requirement?.owner_id),
                            )?.industry_name
                          : state.farmers.find((item) =>
                              sameId(item.id, residue?.farmer_id),
                            )?.name;
                        const farmerBank = api.getBankAccount(
                          residue?.farmer_id ?? order.farmer_id,
                        );
                        return (
                          <OrderCard
                            key={order.id}
                            order={{
                              ...order,
                              crop_type:
                                order.crop_type ??
                                residue?.crop_type ??
                                requirement?.crop_type,
                              quality_requirements:
                                order.quality_requirements ??
                                requirement?.quality_requirements,
                              partner: order.partner ?? partner,
                              farmer_bank: farmerBank,
                            }}
                            role={role}
                            actorId={profileId}
                            onChange={(status) =>
                              refresh(t("Order") + " " + t(status) + ".")
                            }
                          />
                        );
                      })}
                    </div>
                  ) : (
                    !syncing && (
                      <Empty title={t("No purchase offers yet")}>
                        <p>
                          {farmer
                            ? t("Offers from buyers will appear here.")
                            : t(
                                "Find a farmer to send your first purchase offer.",
                              )}
                        </p>
                      </Empty>
                    )
                  )}
                </>
              )}
              {tab === "payments" && (() => {
                const myBank = farmer ? api.getBankAccount(profileId) : null;
                const paymentOrders = orders.filter(
                  (order) =>
                    order.pickup?.funds_status === "secured_simulated" ||
                    order.pickup?.payment_status === "paid_simulated" ||
                    order.status?.toLowerCase() === "completed",
                );
                const securedTotal = paymentOrders
                  .filter(
                    (o) =>
                      o.status?.toLowerCase() !== "completed" &&
                      o.pickup?.payout_status !== "paused",
                  )
                  .reduce((sum, o) => {
                    const qty = Number(
                      o.pickup?.net_weight_t ??
                        o.offered_quantity_t ??
                        o.accepted_quantity ??
                        0,
                    );
                    const p = Number(
                      o.agreed_price_per_tonne_inr ??
                        o.offered_price_per_tonne_inr ??
                        o.offered_price ??
                        0,
                    );
                    return sum + qty * p;
                  }, 0);
                const releasedTotal = paymentOrders
                  .filter((o) => o.status?.toLowerCase() === "completed")
                  .reduce((sum, o) => {
                    const qty = Number(
                      o.actual_quantity_delivered_t ??
                        o.pickup?.net_weight_t ??
                        o.offered_quantity_t ??
                        o.accepted_quantity ??
                        0,
                    );
                    const p = Number(
                      o.agreed_price_per_tonne_inr ??
                        o.offered_price_per_tonne_inr ??
                        o.offered_price ??
                        0,
                    );
                    return sum + qty * p;
                  }, 0);
                return (
                  <div className="payments-view">
                    <div className="pickup-demo-banner">
                      {t("Demo only — no money moved")}
                    </div>
                    <div className="two-col">
                      <article className="panel metric">
                        <strong>{money(securedTotal)}</strong>
                        <span>{t("Funds secured — simulated")}</span>
                      </article>
                      <article className="panel metric">
                        <strong>{money(releasedTotal)}</strong>
                        <span>
                          {farmer
                            ? t("Payout released — simulated")
                            : t("Total paid — simulated")}
                        </span>
                      </article>
                    </div>
                    {farmer && (
                      <BankAccountCard
                        farmerId={profileId}
                        account={myBank}
                        onSave={() => setState(getState())}
                      />
                    )}
                    <section className="journal-table-section">
                      <h2>{t("Payment & payout history")}</h2>
                      {paymentOrders.length ? (
                        <div className="panel journal-table-wrap">
                          <table className="journal-table">
                            <thead>
                              <tr>
                                <th>{t("Order")}</th>
                                <th>{t("Method / Bank")}</th>
                                <th>{t("Amount")}</th>
                                <th>{t("Status")}</th>
                              </tr>
                            </thead>
                            <tbody>
                              {[...paymentOrders].reverse().map((order) => {
                                const qty = Number(
                                  order.actual_quantity_delivered_t ??
                                    order.pickup?.net_weight_t ??
                                    order.offered_quantity_t ??
                                    order.accepted_quantity ??
                                    0,
                                );
                                const p = Number(
                                  order.agreed_price_per_tonne_inr ??
                                    order.offered_price_per_tonne_inr ??
                                    order.offered_price ??
                                    0,
                                );
                                const done =
                                  order.status?.toLowerCase() === "completed";
                                const paused =
                                  order.pickup?.payout_status === "paused";
                                return (
                                  <tr key={order.id}>
                                    <td>
                                      <div className="crop-meta">
                                        <span className="crop-title">
                                          {t("Order #")}
                                          {order.id}
                                        </span>
                                        {order.pickup?.payment_ref && (
                                          <span className="crop-sub">
                                            {order.pickup.payment_ref}
                                          </span>
                                        )}
                                      </div>
                                    </td>
                                    <td>
                                      <div className="crop-meta">
                                        <span className="crop-title">
                                          {order.pickup?.payment_method
                                            ? t(order.pickup.payment_method)
                                            : t("Demo escrow")}
                                        </span>
                                        {order.pickup?.recipient_bank_label && (
                                          <span className="crop-sub">
                                            {order.pickup.recipient_bank_label}
                                          </span>
                                        )}
                                      </div>
                                    </td>
                                    <td className="qty-cell">
                                      {money(qty * p)}
                                    </td>
                                    <td>
                                      <span
                                        className={
                                          "pill " +
                                          (paused
                                            ? "high"
                                            : done
                                              ? "listed"
                                              : "medium")
                                        }
                                      >
                                        {paused
                                          ? t("Paused")
                                          : done
                                            ? t("Released (demo)")
                                            : t("Secured (demo)")}
                                      </span>
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      ) : (
                        <Empty title={t("No payment records yet")}>
                          <p>
                            {t(
                              "Payments appear here after a buyer passes pickup inspection.",
                            )}
                          </p>
                        </Empty>
                      )}
                    </section>
                  </div>
                );
              })()}
              {tab === "impact" &&
                (dataError ? (
                  <div className="error" role="alert">
                    {dataError}{" "}
                    <button
                      className="button secondary"
                      onClick={() => setVersion((value) => value + 1)}
                    >
                      {t("Retry")}
                    </button>
                  </div>
                ) : impact ? (
                  <ImpactCard impact={impact} />
                ) : (
                  <p role="status">{t("Loading impact…")}</p>
                ))}
              {["overview", "matches"].includes(tab) && profile && (
                <section className="panel recommendation">
                  <div className="advisor-thumb">
                    <img
                      src={farmer ? "/bale.jpg" : "/harvest.jpg"}
                      alt=""
                      aria-hidden="true"
                    />
                  </div>
                  <div>
                    <span className="advisor-label">
                      <Compass size={15} />
                      {demo ? t("Suggested next step") : t("Farm advisor")}
                    </span>
                    <h3>
                      {farmer
                        ? t("Plan your straw sale")
                        : t("Plan your biomass purchase")}
                    </h3>
                    <p style={{ whiteSpace: "pre-line", lineHeight: 1.55 }}>
                      {tip ||
                        (farmer
                          ? t(
                              "Get advice on protecting your residue and finding a buyer.",
                            )
                          : t(
                              "Get advice on sourcing your next batch of biomass.",
                            ))}
                    </p>
                    {tipError && (
                      <p className="error" role="alert">
                        {tipError}
                      </p>
                    )}
                  </div>
                  <button
                    className="button primary"
                    onClick={recommend}
                    disabled={tipBusy}
                  >
                    {tipBusy
                      ? t("Loading…")
                      : tip
                        ? t("Refresh advice")
                        : t("Get advice")}
                  </button>
                </section>
              )}
            </>
          )}
        </div>
      </main>
    </div>
  );
}
