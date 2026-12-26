"use client";

import { useRouter } from "next/navigation";
import { createContext, useContext, useMemo, type ReactNode } from "react";
import { directionOf, translator, type Locale, type Translator } from "@/lib/i18n";
import { setPreference } from "@/lib/preferences";

interface I18n {
  locale: Locale;
  t: Translator;
}

const Context = createContext<I18n | null>(null);

export function I18nProvider({ locale, children }: { locale: Locale; children: ReactNode }) {
  const value = useMemo(() => ({ locale, t: translator(locale) }), [locale]);
  return <Context value={value}>{children}</Context>;
}

export function useI18n(): I18n {
  // Components can be tested without the provider; they then speak English.
  return useContext(Context) ?? FALLBACK;
}
const FALLBACK: I18n = { locale: "en", t: translator("en") };

export const useT = (): Translator => useI18n().t;

/** The server renders every page in the chosen language, so it has to be asked again. */
export function useSetLocale() {
  const router = useRouter();
  return (locale: Locale) => {
    setPreference("locale", locale);
    document.documentElement.lang = locale;
    document.documentElement.dir = directionOf(locale);
    router.refresh();
  };
}
