import { t } from "../locale";
import { useEffect, useState } from "react";
import {
  ArrowRight,
  Building2,
  Leaf,
  Plus,
  Sparkles,
  Wheat,
  X,
} from "lucide-react";
import Navbar from "../components/Navbar";
import FarmerForm, { ProfileForm } from "../components/FarmerForm";
import OwnerForm from "../components/OwnerForm";
import BuyerCard from "../components/BuyerCard";
import QualityCard from "../components/QualityCard";
import RiskCard from "../components/RiskCard";
import OrderCard from "../components/OrderCard";
import ImpactCard from "../components/ImpactCard";
import LoginView from "../components/LoginView";
import { api, demo, getState, money, number, readOrders } from "../api";

const sameId = (a, b) => a != null && b != null && String(a) === String(b);

function OfferForm({ match, listings, onSave }) {
  const requirements = listings.filter(
    (item) => item.crop_type === match.crop_type,
  );
  const [id, setId] = useState(requirements[0]?.id);
  const selected = requirements.find((item) => sameId(item.id, id));
  const [quantity, setQuantity] = useState("");
  const [price, setPrice] = useState(selected?.price ?? "");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const residueId = match.residue_id ?? match.residue?.id;
  const limit = Math.min(
    Number(match.quantity) || Infinity,
    selected?.quantity ?? Infinity,
  );
  async function submit(event) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      await api.offer({
        residue_id: residueId,
        requirement_id: selected.id,
        accepted_quantity: Number(quantity),
        offered_price: Number(price),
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
                  {t(item.crop_type)} {t("·")} {item.quantity} {t("tonnes")}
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
    (sum, item) => sum + Number(item.quantity),
    0,
  );
  const total = orders
    .filter((order) =>
      ["accepted", "completed"].includes(order.status?.toLowerCase()),
    )
    .reduce(
      (sum, item) => sum + item.accepted_quantity * item.offered_price,
      0,
    );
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
  async function recommend() {
    setTipBusy(true);
    setTipError("");
    try {
      const result = await api.recommend({
        role,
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

  const tabs = {
    overview: t("Overview"),
    listings: farmer ? t("My listings") : t("My requirements"),
    matches: farmer ? t("Find buyers") : t("Find farmers"),
    orders: t("Offers & orders"),
    impact: t("Environmental impact"),
  };
  return (
    <div className="app-shell">
      <Navbar role={role} tab={tab} select={select} onLogout={handleLogout} />
      <main id="main" className="dashboard">
        <header className="dash-header">
          <span>
            {farmer ? t("Farmer dashboard") : t("Industry dashboard")}
          </span>
          <div className="profile">
            {demo && <span className="pill mobile-demo">{t("Demo")}</span>}
            {name && <span>{name}</span>}
            <span className="avatar" aria-hidden="true">
              {name ? (
                name
                  .split(/\s+/)
                  .slice(0, 2)
                  .map((part) => part[0])
                  .join("")
              ) : farmer ? (
                <Wheat size={17} />
              ) : (
                <Building2 size={17} />
              )}
            </span>
          </div>
        </header>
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
                    <h1>
                      {name
                        ? farmer
                          ? t("Welcome,") + " " + name.split(" ")[0]
                          : t("Welcome back")
                        : farmer
                          ? t("Sell your crop residue")
                          : t("Source biomass")}
                    </h1>
                    <p>
                      {farmer
                        ? t(
                            "List your straw, check its quality, and find buyers looking for your crop.",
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
                      {profile && (
                        <button
                          className="button secondary"
                          onClick={() => select("matches")}
                        >
                          {farmer ? t("Find buyers") : t("Find farmers")}{" "}
                          <ArrowRight size={17} />
                        </button>
                      )}
                    </div>
                  </section>
                  <div className="three-col overview-stats">
                    <article className="panel metric">
                      <strong>
                        {number(quantity)} {t("t")}
                      </strong>
                      <span>
                        {farmer ? t("Residue listed") : t("Biomass requested")}
                      </span>
                    </article>
                    <article className="panel metric">
                      <strong>{pending.length}</strong>
                      <span>{t("Pending offers")}</span>
                    </article>
                    <article className="panel metric">
                      <strong>{money(total)}</strong>
                      <span>
                        {farmer
                          ? t("Accepted offer value")
                          : t("Accepted purchase value")}
                      </span>
                    </article>
                  </div>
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
                            {t(item.crop_type)}{" "}
                            {t(farmer ? "residue" : "requirement")}
                          </h3>
                          <span className="pill status">
                            {number(item.quantity)} {t("t")}
                          </span>
                        </div>
                        {farmer ? (
                          <>
                            <p>
                              {t("Harvested")} {item.harvest_date} {t("·")}{" "}
                              {t(item.storage_conditions)}
                            </p>
                            {item.field_clearing_deadline && (
                              <p>
                                {t("Clear by")} {item.field_clearing_deadline}
                              </p>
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
                  <div className="two-col">
                    {matches.map((item, index) => (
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
                        return (
                          <OrderCard
                            key={order.id}
                            order={{
                              ...order,
                              crop_type:
                                order.crop_type ??
                                residue?.crop_type ??
                                requirement?.crop_type,
                              partner: order.partner ?? partner,
                            }}
                            role={role}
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
                  <span className="tile-icon warm">
                    <Sparkles size={21} />
                  </span>
                  <div>
                    <h3>
                      {demo ? t("Suggested next step") : t("AI recommendation")}
                    </h3>
                    <p>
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
                    className="button secondary"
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
