import { useEffect, useState } from "react";
import { language } from "./locale";
import { Routes, Route, Navigate } from "react-router-dom";
import Home from "./pages/Home";
import FarmerDashboard from "./pages/FarmerDashboard";
import OwnerDashboard from "./pages/OwnerDashboard";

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
        <Route path="/farmer" element={<FarmerDashboard />} />
        <Route path="/owner" element={<OwnerDashboard />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </>
  );
}
