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
import HelpChat from "../components/HelpChat";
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
function WheatStalk({ height, delay, duration, golden }) {
  const stemColor = golden ? "#7d6822" : "#4a5d21";
  const grainMain = golden ? "#e3a130" : "#899a37";
  const grainShade = golden ? "#b87414" : "#5e7023";
  const grainHighlight = golden ? "#f8ce6a" : "#b8c660";
  const leafColor = golden ? "#8f7a2c" : "#566b27";

  return (
    <svg
      className="wheat-stalk"
      viewBox="0 0 64 170"
      style={{
        height: height + "%",
        animationDelay: delay + "s",
        animationDuration: duration + "s",
      }}
      aria-hidden="true"
    >
      {/* Curved tapered stem */}
      <path
        d="M32 170 C30 132, 26 96, 36 52"
        stroke={stemColor}
        strokeWidth="2.8"
        strokeLinecap="round"
        fill="none"
      />
      {/* Left leaf blade */}
      <path
        d="M29 138 C16 122, 6 106, 2 84 C11 100, 21 114, 30 130 Z"
        fill={leafColor}
        opacity="0.9"
      />
      {/* Right leaf blade */}
      <path
        d="M30 116 C44 102, 54 90, 61 72 C51 86, 40 98, 29 109 Z"
        fill={leafColor}
        opacity="0.82"
      />
      {/* Awns / wheat whiskers */}
      <g stroke={grainShade} strokeWidth="0.9" strokeLinecap="round" opacity="0.72">
        <path d="M36 48 L31 20" />
        <path d="M39 43 L38 12" />
        <path d="M43 38 L47 10" />
        <path d="M47 34 L56 16" />
        <path d="M34 56 L24 30" />
        <path d="M48 44 L59 30" />
      </g>
      {/* Overlapping golden grain kernels (left side) */}
      <g stroke={grainShade} strokeWidth="0.8">
        <ellipse cx="29" cy="64" rx="4.2" ry="7.8" transform="rotate(-24 29 64)" fill={grainMain} />
        <ellipse cx="31" cy="54" rx="4.0" ry="7.5" transform="rotate(-22 31 54)" fill={grainHighlight} />
        <ellipse cx="33" cy="44" rx="3.8" ry="7.2" transform="rotate(-19 33 44)" fill={grainMain} />
        <ellipse cx="36" cy="35" rx="3.5" ry="6.7" transform="rotate(-15 36 35)" fill={grainHighlight} />
        {/* Overlapping golden grain kernels (right side) */}
        <ellipse cx="39" cy="60" rx="4.2" ry="7.8" transform="rotate(24 39 60)" fill={grainShade} />
        <ellipse cx="41" cy="50" rx="4.0" ry="7.5" transform="rotate(22 41 50)" fill={grainMain} />
        <ellipse cx="43" cy="41" rx="3.8" ry="7.0" transform="rotate(19 43 41)" fill={grainHighlight} />
        <ellipse cx="44" cy="32" rx="3.4" ry="6.4" transform="rotate(16 44 32)" fill={grainMain} />
        {/* Tip kernel */}
        <ellipse cx="40" cy="24" rx="3.2" ry="6.5" transform="rotate(8 40 24)" fill={grainHighlight} />
      </g>
    </svg>
  );
}

const stalkConfigs = [
  [66, -0.4, 3.6],
  [84, -1.2, 4.1],
  [96, -0.8, 3.4],
  [74, -2.0, 4.4],
  [90, -1.6, 3.8],
  [68, -0.2, 4.2],
  [82, -2.4, 3.5],
];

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
          {stalkConfigs.map(([height, delay, duration], i) => (
            <WheatStalk
              key={i}
              height={height}
              delay={delay - side * 0.7}
              duration={duration}
              golden={side === 0 || i % 2 === 0}
            />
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
                "farmer",
                "I’m a farmer",
                "Sell my crop residue and earn more",
              ],
              [
                "owner",
                "I’m an industry owner",
                "Buy biomass directly from farmers",
              ],
            ].map(([path, title, description]) => (
              <Link key={path} to={"/" + path}>
                {path === "farmer" ? (
                  <img
                    src="/farmer-avatar.jpg"
                    alt=""
                    className="role-photo"
                    aria-hidden="true"
                  />
                ) : (
                  <Factory aria-hidden="true" />
                )}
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
      <HelpChat />
    </div>
  );
}
