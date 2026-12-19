import translations from "./translations.json";
export let language = localStorage.getItem("parali-language") || "en";
export function changeLanguage(value) {
  language = value;
  document.documentElement.lang = value;
  localStorage.setItem("parali-language", value);
  document.title = t("Parali") + " " + t("Bazaar");
}
export function t(text) {
  if (language === "en" || typeof text !== "string") return text;
  const idx = language === "hi" ? 0 : 1;
  if (translations[text]?.[idx]) return translations[text][idx];
  if (text.includes(", ")) {
    const parts = text.split(", ");
    const translated = parts.map((part) => translations[part.trim()]?.[idx] ?? part);
    if (translated.some((part, i) => part !== parts[i])) {
      return translated.join(", ");
    }
  }
  return text;
}
changeLanguage(language);
