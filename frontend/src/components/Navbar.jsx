import Language from "./Language";
import { t } from "../locale";
import { Link } from "react-router-dom";
import {
  ArrowLeftRight,
  Home as HomeIcon,
  Leaf,
  Wheat,
  Users,
  BarChart3,
  LogOut,
  Building2,
  Wallet,
} from "lucide-react";
import { demo } from "../api";

export function Brand() {
  return (
    <Link to="/" className="brand">
      <span className="brand-icon">
        <Wheat size={22} />
      </span>
      {t("Parali")} <span>{t("Bazaar")}</span>
    </Link>
  );
}

const navItems = (role) => [
  ["overview", t("Overview"), HomeIcon],
  [
    "listings",
    role === "owner" ? t("My requirements") : t("My crops"),
    Wheat,
  ],
  [
    "matches",
    role === "owner" ? t("Farmers") : t("Buyers"),
    Users,
  ],
  ["orders", t("Offers & orders"), Leaf],
  ["payments", t("Payments"), Wallet],
  ["impact", t("Impact"), BarChart3],
];

export default function Navbar({ role, tab, select, onLogout, userName }) {
  const farmer = role === "farmer";
  return (
    <header className="journal-nav">
      <div className="journal-nav-top">
        <Brand />
        <div className="journal-nav-right">
          {demo && (
            <span className="demo">
              <span /> {t("Demo workspace")}
            </span>
          )}
          <Language />
          <div className="profile">
            {userName && <span className="profile-name">{userName}</span>}
            <span className="avatar" aria-hidden="true">
              {userName ? (
                userName
                  .split(/\s+/)
                  .slice(0, 2)
                  .map((part) => part[0])
                  .join("")
              ) : farmer ? (
                <Wheat size={16} />
              ) : (
                <Building2 size={16} />
              )}
            </span>
          </div>
        </div>
      </div>

      <div className="journal-nav-bottom">
        <nav aria-label={t("Dashboard")}>
          {navItems(role).map(([id, label, Icon]) => (
            <button
              type="button"
              className={tab === id ? "selected" : ""}
              key={id}
              aria-current={tab === id ? "page" : undefined}
              onClick={() => select(id)}
            >
              <Icon size={17} strokeWidth={1.9} />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="journal-nav-actions">
          <Link className="nav-action" to={farmer ? "/owner" : "/farmer"}>
            <ArrowLeftRight size={15} />
            <span>
              {t("Switch to")} {t(farmer ? "industry" : "farmer")}
            </span>
          </Link>
          {onLogout && (
            <button type="button" className="nav-action" onClick={onLogout}>
              <LogOut size={15} />
              <span>{t("Log out")}</span>
            </button>
          )}
        </div>
      </div>
    </header>
  );
}
