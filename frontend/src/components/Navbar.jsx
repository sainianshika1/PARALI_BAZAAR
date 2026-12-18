import Language from "./Language";
import { t } from "../locale";
import { Link } from "react-router-dom";
import {
  ArrowLeftRight,
  LayoutDashboard,
  Leaf,
  Wheat,
  ClipboardList,
  Handshake,
  BarChart3,
  LogOut,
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

const navItems = () => [
  ["overview", t("Overview"), LayoutDashboard],
  ["listings", t("My crop listings"), ClipboardList],
  ["matches", t("Find buyers"), Handshake],
  ["orders", t("Offers & orders"), Leaf],
  ["impact", t("Impact"), BarChart3],
];

export default function Navbar({ role, tab, select, onLogout }) {
  return (
    <aside className="sidebar">
      <Brand />
      <Language />
      <div className="workspace-label">
        {role === "farmer" ? t("FARMER WORKSPACE") : t("INDUSTRY WORKSPACE")}
      </div>
      <nav aria-label={t("Dashboard")}>
        {navItems().map(([id, label, Icon]) => (
          <button
            type="button"
            className={tab === id ? "selected" : ""}
            key={id}
            aria-current={tab === id ? "page" : undefined}
            onClick={() => select(id)}
          >
            <Icon size={19} />{" "}
            <span>
              {role === "owner" && id === "listings"
                ? t("My requirements")
                : role === "owner" && id === "matches"
                  ? t("Find farmers")
                  : label}
            </span>
          </button>
        ))}
      </nav>
      <div className="sidebar-bottom">
        {demo && (
          <div className="demo">
            <span /> {t("Demo workspace")}
          </div>
        )}
        <Link className="switch" to={role === "farmer" ? "/owner" : "/farmer"}>
          <ArrowLeftRight size={17} /> {t("Switch to")}{" "}
          {t(role === "farmer" ? "industry" : "farmer")}
        </Link>
        {onLogout && (
          <button type="button" className="switch" onClick={onLogout}>
            <LogOut size={17} /> {t("Log out")}
          </button>
        )}
      </div>
    </aside>
  );
}
