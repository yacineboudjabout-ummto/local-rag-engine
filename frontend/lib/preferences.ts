/** Language and theme are kept in cookies, because the server needs them for the first paint.
 * Otherwise a page would appear in the wrong direction or colour and then change. */
export const COOKIES = { locale: "rag.locale", theme: "rag.theme" } as const;
export type Theme = "light" | "dark";

const YEAR = 60 * 60 * 24 * 365;

export function setPreference(name: keyof typeof COOKIES, value: string | null) {
  const age = value === null ? 0 : YEAR;
  document.cookie = `${COOKIES[name]}=${value ?? ""}; path=/; max-age=${age}; samesite=strict`;
}

export const isTheme = (value: unknown): value is Theme => value === "light" || value === "dark";
