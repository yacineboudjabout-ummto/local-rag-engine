import { ar } from "./ar";
import { en, type MessageKey, type Messages } from "./en";
import { fr } from "./fr";

export const LOCALES = ["en", "fr", "ar"] as const;
export type Locale = (typeof LOCALES)[number];
export type { MessageKey };

export const LOCALE_NAMES: Record<Locale, string> = { en: "English", fr: "Français", ar: "العربية" };
const MESSAGES: Record<Locale, Messages> = { en, fr, ar };

export const isLocale = (value: unknown): value is Locale => LOCALES.includes(value as Locale);
export const directionOf = (locale: Locale): "ltr" | "rtl" => (locale === "ar" ? "rtl" : "ltr");

/** Digits stay Latin in Arabic too: they stand next to file names, codes and page numbers. */
const tag = (locale: Locale) => (locale === "ar" ? "ar-u-nu-latn" : locale === "en" ? "en-GB" : locale);

export interface Translator {
  (key: MessageKey, values?: Record<string, string | number>): string;
}

export function translator(locale: Locale): Translator {
  const rules = new Intl.PluralRules(tag(locale));
  const numbers = new Intl.NumberFormat(tag(locale));
  // File names, codes and units are written from left to right also inside Arabic text.
  const isolate = (value: string) => (directionOf(locale) === "rtl" && value ? `\u2068${value}\u2069` : value);
  return (key, values = {}) => {
    const message = MESSAGES[locale][key];
    const text = typeof message === "string" ? message : (message[rules.select(Number(values.count))] ?? message.other);
    return text.replace(/\{(\w+)\}/g, (_, name: string) => {
      const value = values[name];
      return typeof value === "number" ? numbers.format(value) : isolate(value ?? "");
    });
  };
}

export const formatDay = (iso: string, locale: Locale): string =>
  new Date(iso).toLocaleDateString(tag(locale), { day: "numeric", month: "short" });

export const formatMoment = (iso: string, locale: Locale): string =>
  new Date(iso).toLocaleString(tag(locale), { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
