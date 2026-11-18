"use client";

import React, { createContext, useContext, useEffect, useState } from "react";
import { translations } from "@/lib/translations";

type Language = "en" | "am";

interface LanguageContextType {
  language: Language;
  setLanguage: (lang: Language) => void;
  t: (key: string, section?: string) => string;
}

const LanguageContext = createContext<LanguageContextType | undefined>(undefined);

export function LanguageProvider({ children }: { children: React.ReactNode }) {
  const [language, setLanguageState] = useState<Language>("en");
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    if (typeof window !== "undefined") {
      const saved = window.localStorage.getItem("app-language") as Language;
      if (saved === "en" || saved === "am") {
        setLanguageState(saved);
      }
    }
    setMounted(true);
  }, []);

  const setLanguage = (lang: Language) => {
    setLanguageState(lang);
    if (typeof window !== "undefined") {
      window.localStorage.setItem("app-language", lang);
    }
  };

  const t = (key: string, section: string = "common"): string => {
    const currentLang = mounted ? language : "en";
    const sectionDict = translations[section];
    if (!sectionDict) return key;
    
    const keys = key.split(".");
    let current: any = sectionDict;
    for (const k of keys) {
      if (current === null || current === undefined) return key;
      current = current[k];
    }
    
    if (current && typeof current === "object" && "en" in current && "am" in current) {
      return currentLang === "am" ? current.am : current.en;
    }
    return typeof current === "string" ? current : key;
  };

  return (
    <LanguageContext.Provider value={{ language, setLanguage, t }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useLanguage() {
  const context = useContext(LanguageContext);
  if (context === undefined) {
    throw new Error("useLanguage must be used within a LanguageProvider");
  }
  return context;
}
