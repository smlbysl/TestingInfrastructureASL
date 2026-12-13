// Dil: Türkçe (kaynak metin) ve İngilizce. t("Türkçe metin") İngilizce seçiliyse karşılığını verir;
// sözlükte olmayan metin olduğu gibi kalır. tf("... {ad} ...", { ad }) yer tutucuları doldurur.
import React, { createContext, useContext, useEffect, useState } from 'react';
import { EN } from './i18n_en';

export type Lang = 'tr' | 'en';

const LangContext = createContext<{ lang: Lang; setLang: (l: Lang) => void }>({ lang: 'tr', setLang: () => {} });

const stored = (): Lang => {
  try {
    const v = window.localStorage.getItem('asl-ui-lang');
    if (v === 'en' || v === 'tr') return v;
  } catch {
    /* localStorage may be closed (sandboxed page) */
  }
  return typeof navigator !== 'undefined' && !navigator.language?.toLowerCase().startsWith('tr') ? 'en' : 'tr';
};

export const LangProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [lang, setLang] = useState<Lang>(stored);
  useEffect(() => {
    try {
      window.localStorage.setItem('asl-ui-lang', lang);
    } catch {
      /* ignore */
    }
    document.documentElement.lang = lang;
  }, [lang]);
  return <LangContext.Provider value={{ lang, setLang }}>{children}</LangContext.Provider>;
};

export const translate = (lang: Lang, s: string): string => (lang === 'en' ? EN[s] ?? s : s);

export const useLang = () => useContext(LangContext);

/** t(): metin çevirici; tf(): yer tutuculu metin. */
export const useT = () => {
  const { lang } = useContext(LangContext);
  const t = (s: string) => translate(lang, s);
  return t;
};

export const fill = (s: string, vars: Record<string, string | number>) =>
  s.replace(/\{(\w+)\}/g, (_, k) => (k in vars ? String(vars[k]) : `{${k}}`));
