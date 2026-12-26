"use client";

import { useI18n, useSetLocale } from "@/components/providers/i18n";
import { useTheme } from "@/components/providers/theme";
import { LOCALE_NAMES, LOCALES, type Locale } from "@/lib/i18n";
import { isTheme } from "@/lib/preferences";

const look = "h-8 min-w-0 flex-1 rounded-md bg-transparent text-ink hover:bg-raised";

/** Theme and language. Both apply at once and are remembered by this browser. */
export function Preferences() {
  const { locale, t } = useI18n();
  const setLocale = useSetLocale();
  const { theme, setTheme } = useTheme();

  return (
    <div className="space-y-0.5 text-sm">
      <label className="flex items-center justify-between gap-2">
        <span className="text-ink-2">{t("theme.label")}</span>
        <select
          value={theme ?? ""}
          onChange={(event) => setTheme(isTheme(event.target.value) ? event.target.value : null)}
          className={look}
        >
          <option value="">{t("theme.system")}</option>
          <option value="light">{t("theme.light")}</option>
          <option value="dark">{t("theme.dark")}</option>
        </select>
      </label>
      <label className="flex items-center justify-between gap-2">
        <span className="text-ink-2">{t("language.label")}</span>
        <select value={locale} onChange={(event) => setLocale(event.target.value as Locale)} className={look}>
          {LOCALES.map((name) => (
            <option key={name} value={name} lang={name}>
              {LOCALE_NAMES[name]}
            </option>
          ))}
        </select>
      </label>
    </div>
  );
}
