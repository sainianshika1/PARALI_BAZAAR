import { Languages } from "lucide-react";
import { language, changeLanguage } from "../locale";
export default function Language() {
  return (
    <label className="language">
      <Languages size={18} />
      <select
        aria-label="Language / भाषा / ਭਾਸ਼ਾ"
        value={language}
        onChange={(event) => {
          changeLanguage(event.target.value);
          window.dispatchEvent(new Event("languagechange"));
        }}
      >
        <option value="en">English</option>
        <option value="hi">हिन्दी</option>
        <option value="pa">ਪੰਜਾਬੀ</option>
      </select>
    </label>
  );
}
