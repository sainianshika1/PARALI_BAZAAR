import { useEffect, useState } from "react";
import { language } from "./locale";
import { Routes, Route, Navigate, useNavigate } from "react-router-dom";
import Home from "./pages/Home";
import FarmerDashboard from "./pages/FarmerDashboard";
import OwnerDashboard from "./pages/OwnerDashboard";
import LoginView from "./components/LoginView";

function LoginRoute({ initialRole = "farmer", allowRoleSwitch = false }) {
  const navigate = useNavigate();
  return (
    <LoginView
      initialRole={initialRole}
      allowRoleSwitch={allowRoleSwitch}
      onSuccess={(_, role) => navigate("/" + role, { replace: true })}
    />
  );
}

export default function App() {
  const [, setLanguage] = useState(language);
  useEffect(() => {
    const update = () => setLanguage(language);
    window.addEventListener("languagechange", update);
    return () => window.removeEventListener("languagechange", update);
  }, []);
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <Routes>
        <Route path="/" element={<Home />} />
        <Route
          path="/login"
          element={<LoginRoute allowRoleSwitch />}
        />
        <Route
          path="/farmer/login"
          element={<LoginRoute initialRole="farmer" />}
        />
        <Route
          path="/owner/login"
          element={<LoginRoute initialRole="owner" />}
        />
        <Route path="/farmer" element={<FarmerDashboard />} />
        <Route path="/owner" element={<OwnerDashboard />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}
