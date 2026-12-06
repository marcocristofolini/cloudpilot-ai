import i18n from "i18next";
import LanguageDetector from "i18next-browser-languagedetector";
import { initReactI18next } from "react-i18next";
import en from "./locales/en/translation.json";
import ptBR from "./locales/pt-BR/translation.json";

export const LANGUAGES = ["pt-BR", "en"] as const;
export type Language = (typeof LANGUAGES)[number];
export const STORAGE_KEY = "cp-lang";

// pt-* -> pt-BR, en-* -> en; anything else falls back to pt-BR.
const normalize = (l: string): string => (l.toLowerCase().startsWith("en") ? "en" : "pt-BR");

void i18n
  .use(LanguageDetector)
  .use(initReactI18next)
  .init({
    resources: { en: { translation: en }, "pt-BR": { translation: ptBR } },
    supportedLngs: [...LANGUAGES],
    fallbackLng: "pt-BR",
    // Only an explicit choice is stored (see setLanguage), so first-visit detection never overwrites a preference.
    detection: { order: ["localStorage", "navigator"], lookupLocalStorage: STORAGE_KEY, caches: [], convertDetectedLanguage: normalize },
    interpolation: { escapeValue: false }, // React escapes
    returnNull: false,
  });

const syncHtmlLang = (l: string) => {
  document.documentElement.lang = l;
};
syncHtmlLang(i18n.resolvedLanguage ?? "pt-BR");
i18n.on("languageChanged", syncHtmlLang);

export function setLanguage(l: Language) {
  localStorage.setItem(STORAGE_KEY, l);
  return i18n.changeLanguage(l);
}

export const currentLocale = () => i18n.resolvedLanguage ?? "pt-BR";

/** Intl helpers. Amounts stay USD whatever the UI language; only separators/format change. */
export const formatUsd = (n: number) => new Intl.NumberFormat(currentLocale(), { style: "currency", currency: "USD", currencyDisplay: "code" }).format(n);
export const formatDateTime = (iso: string) => new Intl.DateTimeFormat(currentLocale(), { dateStyle: "short", timeStyle: "short" }).format(new Date(iso));
export const formatNumber = (n: number) => new Intl.NumberFormat(currentLocale()).format(n);

export default i18n;
