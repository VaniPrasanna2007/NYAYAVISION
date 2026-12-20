import React, { createContext, useCallback, useContext, useEffect, useState } from 'react';
import { TRANSLATIONS, UI_LANGUAGE_LABELS, type UILanguage } from './translations';

const STORAGE_KEY = 'nyaya_vision_ui_language';

interface LanguageContextValue {
  language: UILanguage;
  setLanguage: (lang: UILanguage) => void;
  t: (key: string, fallback?: string) => string;
  speechLocale: string;
}

const LanguageContext = createContext<LanguageContextValue>({
  language: 'en',
  setLanguage: () => {},
  t: (key, fallback) => TRANSLATIONS.en[key] ?? fallback ?? key,
  speechLocale: 'en-IN',
});

export const LanguageProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [language, setLanguageState] = useState<UILanguage>(() => {
    const saved = localStorage.getItem(STORAGE_KEY);
    return saved === 'te' || saved === 'hi' || saved === 'en' ? saved : 'en';
  });

  const setLanguage = useCallback((lang: UILanguage) => {
    setLanguageState(lang);
    localStorage.setItem(STORAGE_KEY, lang);
    document.documentElement.lang = lang;
  }, []);

  useEffect(() => {
    document.documentElement.lang = language;
  }, [language]);

  const t = useCallback(
    (key: string, fallback?: string) => {
      return TRANSLATIONS[language]?.[key] ?? TRANSLATIONS.en[key] ?? fallback ?? key;
    },
    [language],
  );

  return (
    <LanguageContext.Provider
      value={{
        language,
        setLanguage,
        t,
        speechLocale: UI_LANGUAGE_LABELS[language].speechLocale,
      }}
    >
      {children}
    </LanguageContext.Provider>
  );
};

export function useLanguage(): LanguageContextValue {
  return useContext(LanguageContext);
}
