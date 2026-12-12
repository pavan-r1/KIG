/* eslint-disable react-refresh/only-export-components */
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { useAuth } from "../context/useAuth";
import { apiRequest } from "../services/api";
import en from "./locales/en.json";
import kn from "./locales/kn.json";
import hi from "./locales/hi.json";
import te from "./locales/te.json";
import ta from "./locales/ta.json";
import ml from "./locales/ml.json";
import mr from "./locales/mr.json";
import bn from "./locales/bn.json";
import gu from "./locales/gu.json";
import pa from "./locales/pa.json";
import or from "./locales/or.json";
import ur from "./locales/ur.json";

export const languages = [
  ["en", "English"], ["kn", "ಕನ್ನಡ"], ["hi", "हिन्दी"], ["te", "తెలుగు"],
  ["ta", "தமிழ்"], ["ml", "മലയാളം"], ["mr", "मराठी"], ["bn", "বাংলা"],
  ["gu", "ગુજરાતી"], ["pa", "ਪੰਜਾਬੀ"], ["or", "ଓଡ଼ିଆ"], ["ur", "اردو"],
] as const;
export type LanguageCode = (typeof languages)[number][0];
const dictionaries: Record<LanguageCode, Record<string, string>> = { en, kn, hi, te, ta, ml, mr, bn, gu, pa, or, ur };
const english: Record<string, string> = en;
type LanguageContextValue = { language: LanguageCode; setLanguage: (language: LanguageCode) => void; t: (key: string) => string };
const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const { user, token } = useAuth();
  const [language, setLanguageState] = useState<LanguageCode>(() => {
    const stored = localStorage.getItem("kig_language");
    return languages.some(([code]) => code === stored) ? stored as LanguageCode : "en";
  });

  useEffect(() => {
    if (!localStorage.getItem("kig_language") && user?.preferred_language && languages.some(([code]) => code === user.preferred_language)) {
      // The authenticated preference arrives asynchronously after session restoration.
      // eslint-disable-next-line react-hooks/set-state-in-effect
      setLanguageState(user.preferred_language as LanguageCode);
    }
  }, [user]);

  useEffect(() => {
    document.documentElement.lang = language;
    document.documentElement.dir = language === "ur" ? "rtl" : "ltr";
  }, [language]);

  const setLanguage = useCallback((next: LanguageCode) => {
    setLanguageState(next);
    localStorage.setItem("kig_language", next);
    if (token) {
      void apiRequest("/api/v1/auth/me/language", { method: "PATCH", body: JSON.stringify({ preferred_language: next }) }, token).catch(() => undefined);
    }
  }, [token]);
  const value = useMemo(() => ({ language, setLanguage, t: (key: string) => dictionaries[language][key] ?? english[key] ?? key }), [language, setLanguage]);
  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  if (!context) throw new Error("useLanguage must be used within LanguageProvider");
  return context;
}

export function languageLocale(language: LanguageCode) {
  return { en: "en-IN", kn: "kn-IN", hi: "hi-IN", te: "te-IN", ta: "ta-IN", ml: "ml-IN", mr: "mr-IN", bn: "bn-IN", gu: "gu-IN", pa: "pa-IN", or: "or-IN", ur: "ur-IN" }[language];
}
