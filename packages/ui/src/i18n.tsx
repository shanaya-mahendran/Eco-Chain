'use client';

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import en from './locales/en.json';
import si from './locales/si.json';
import ta from './locales/ta.json';

export type Lang = 'en' | 'si' | 'ta';

type Tree = { [key: string]: string | { machine?: boolean; review?: string } | Tree };
const DICTS: Record<Lang, Tree> = { en: en as Tree, si: si as Tree, ta: ta as Tree };
const LANGS: Lang[] = ['en', 'si', 'ta'];
const STORAGE_KEY = 'eco.lang';

interface I18nValue {
  lang: Lang;
  setLang: (lang: Lang) => void;
  t: (key: string, vars?: Record<string, string | number>) => string;
  machineTranslated: boolean;
}

const I18nContext = createContext<I18nValue>({
  lang: 'en',
  setLang: () => undefined,
  t: (key) => key,
  machineTranslated: false,
});

function lookup(lang: Lang, key: string): string | undefined {
  const parts = key.split('.');
  let node: Tree | string | undefined = DICTS[lang];
  for (const part of parts) {
    if (node && typeof node === 'object' && part in node) {
      node = (node as Tree)[part] as Tree | string;
    } else {
      return undefined;
    }
  }
  return typeof node === 'string' ? node : undefined;
}

export function I18nProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>('en');

  useEffect(() => {
    const saved = window.localStorage.getItem(STORAGE_KEY);
    if (saved && (LANGS as string[]).includes(saved)) {
      setLangState(saved as Lang);
      document.documentElement.lang = saved;
    }
  }, []);

  const setLang = useCallback((next: Lang) => {
    setLangState(next);
    if (typeof window !== 'undefined') {
      window.localStorage.setItem(STORAGE_KEY, next);
      document.documentElement.lang = next;
    }
  }, []);

  const t = useCallback(
    (key: string, vars?: Record<string, string | number>) => {
      let text = lookup(lang, key) ?? lookup('en', key) ?? key;
      if (vars) {
        for (const [name, value] of Object.entries(vars)) {
          text = text.replaceAll(`{${name}}`, String(value));
        }
      }
      return text;
    },
    [lang],
  );

  const value = useMemo<I18nValue>(() => {
    const meta = DICTS[lang]._meta as { machine?: boolean } | undefined;
    return { lang, setLang, t, machineTranslated: Boolean(meta && meta.machine) };
  }, [lang, setLang, t]);

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nValue {
  return useContext(I18nContext);
}

export const LANGUAGE_NAMES: Record<Lang, string> = { en: 'English', si: 'සිංහල', ta: 'தமிழ்' };
