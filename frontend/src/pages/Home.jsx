import { useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  ArrowRight,
  Factory,
  Wheat,
  Tractor,
  Coins,
  Leaf,
  Handshake,
  Recycle,
  Pause,
  Play,
  X,
} from "lucide-react";
import { Brand } from "../components/Navbar";
import Language from "../components/Language";
import ImpactCard from "../components/ImpactCard";
import { api, demo } from "../api";
import { language, t } from "../locale";
import "./home.css";

const benefits = [
  [Leaf, "Reduce burning", "Cleaner air and healthier fields"],
  [Coins, "Earn more", "Extra income from straw"],
  [Handshake, "Find the right match", "Direct access to buyers"],
  [Recycle, "Reuse residue", "Turn straw into fuel"],
];
const intro =
  "Connect directly with farmers and industry owners to buy and sell crop residue, reduce burning and earn extra income.";
function Fields() {
  const [paused, setPaused] = useState(
    () => matchMedia("(prefers-reduced-motion: reduce)").matches,
  );
  return (
    <div className={"fields " + (paused ? "still" : "")}>
      <div className="hills" aria-hidden="true" />
      <div className="ridge" aria-hidden="true" />
      <div className="furrows" aria-hidden="true" />
      <div className="tractor" aria-hidden="true">
        <Tractor strokeWidth={1.8} />
      </div>
      {[0, 1].map((side) => (
        <div key={side} className={"stalks side" + side} aria-hidden="true">
          {Array.from({ length: 9 }, (_, i) => (
            <i
              key={i}
              style={{
                height: 48 + ((i * 23) % 49) + "%",
                animationDelay: -i * 0.47 + "s",
              }}
            >
              <Wheat size={28} />
            </i>
          ))}
        </div>
      ))}
      <button
        className="motion"
        aria-label={t(paused ? "Play animation" : "Pause animation")}
        onClick={() => setPaused(!paused)}
      >
        {paused ? <Play size={16} /> : <Pause size={16} />}
      </button>
    </div>
  );
}
export default function Home() {
  const dialog = useRef(null);
  const [section, setSection] = useState("");
  const [impact, setImpact] = useState(null);
  const [error, setError] = useState("");
  async function show(title) {
    setSection(title);
    dialog.current.showModal();
    if (title === "Impact") {
      setError("");
      setImpact(null);
      try {
        setImpact(await api.impact());
      } catch (err) {
        setError(err.message);
      }
    }
  }
  return (
    <div className="market">
      <header>
        <Brand />
        <nav>
          <a href="#main">{t("Home")}</a>
          {["How It Works", "Impact", "About"].map((title) => (
            <button key={title} onClick={() => show(title)}>
              {t(title)}
            </button>
          ))}
        </nav>
        <Language />
        <a className="start" href="#roles">
          {t("Get Started")}
        </a>
      </header>
      <main id="main">
        <section className="sunrise">
          {language === "en" ? (
            <>
              <h1>
                Parali <em>Bazaar</em>
              </h1>
              <h2>{t("Turn Crop Residue into Value")}</h2>
            </>
          ) : (
            <h1>
              {t("Turn Crop Residue into Value")}
              <br />
              <em>{t("earn")}</em>
            </h1>
          )}
          <p>{t(intro)}</p>
          <div id="roles">
            {[
              [
                Wheat,
                "farmer",
                "I’m a farmer",
                "Sell my crop residue and earn more",
              ],
              [
                Factory,
                "owner",
                "I’m an industry owner",
                "Buy biomass directly from farmers",
              ],
            ].map(([Icon, path, title, description]) => (
              <Link key={path} to={"/" + path}>
                <Icon aria-hidden="true" />
                <div>
                  <h3>{t(title)}</h3>
                  <span>{t(description)}</span>
                </div>
                <ArrowRight aria-hidden="true" />
              </Link>
            ))}
          </div>
        </section>
        <div className="benefits">
          {benefits.map(([Icon, title, description]) => (
            <div key={title}>
              <Icon aria-hidden="true" />
              <div>
                <h3>{t(title)}</h3>
                <p>{t(description)}</p>
              </div>
            </div>
          ))}
        </div>
        {language !== "en" && (
          <strong className="motto">
            {t("Earn from straw, care for the environment.")}
          </strong>
        )}
        <Fields />
      </main>
      <dialog ref={dialog} aria-labelledby="topic">
        <div className="section-heading">
          <h2 id="topic">{t(section)}</h2>
          <button
            aria-label={t("Close")}
            onClick={() => dialog.current.close()}
          >
            <X />
          </button>
        </div>
        {section === "Impact" ? (
          <>
            {demo && <p>{t("Demo workspace")}</p>}
            {impact ? (
              <ImpactCard impact={impact} />
            ) : (
              <p>{error || t("Loading impact…")}</p>
            )}
          </>
        ) : (
          <p>
            {t(
              section === "About"
                ? intro
                : "Farmers list their straw. Owners post what they need and send offers. Farmers choose an offer, and the buyer arranges collection.",
            )}
          </p>
        )}
      </dialog>
    </div>
  );
}
