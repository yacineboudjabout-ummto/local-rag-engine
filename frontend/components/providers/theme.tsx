"use client";

import { createContext, useCallback, useContext, useMemo, useState, type ReactNode } from "react";
import { setPreference, type Theme } from "@/lib/preferences";

interface Value {
  /** Null follows the system. */
  theme: Theme | null;
  setTheme: (theme: Theme | null) => void;
}
const Context = createContext<Value>({ theme: null, setTheme: () => {} });
export const useTheme = (): Value => useContext(Context);

export function ThemeProvider({ initial, children }: { initial: Theme | null; children: ReactNode }) {
  const [theme, setState] = useState(initial);
  const setTheme = useCallback((next: Theme | null) => {
    setState(next);
    setPreference("theme", next);
    if (next) document.documentElement.dataset.theme = next;
    else delete document.documentElement.dataset.theme;
  }, []);
  return <Context value={useMemo(() => ({ theme, setTheme }), [theme, setTheme])}>{children}</Context>;
}
