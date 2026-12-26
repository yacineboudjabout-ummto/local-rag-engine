import type { Metadata, Viewport } from "next";
import { cookies, headers } from "next/headers";
import type { ReactNode } from "react";
import { ConversationsProvider } from "@/components/ask/conversations";
import { UploadsProvider } from "@/components/library/uploads";
import { I18nProvider } from "@/components/providers/i18n";
import { ThemeProvider } from "@/components/providers/theme";
import { Shell } from "@/components/shell/shell";
import { directionOf, isLocale, type Locale } from "@/lib/i18n";
import { COOKIES, isTheme } from "@/lib/preferences";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Local RAG Engine", template: "%s | Local RAG Engine" },
  description: "Ask your own documents and see the page every answer comes from.",
};

export const viewport: Viewport = {
  themeColor: [
    { media: "(prefers-color-scheme: light)", color: "#d9dfe2" },
    { media: "(prefers-color-scheme: dark)", color: "#1c2125" },
  ],
};

async function preferredLocale(): Promise<Locale> {
  const chosen = (await cookies()).get(COOKIES.locale)?.value;
  if (isLocale(chosen)) return chosen;
  const accepted = (await headers()).get("accept-language") ?? "";
  const wanted = accepted.split(",").map((part) => part.trim().slice(0, 2).toLowerCase());
  return wanted.find(isLocale) ?? "en";
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  const locale = await preferredLocale();
  const theme = (await cookies()).get(COOKIES.theme)?.value;
  return (
    <html lang={locale} dir={directionOf(locale)} data-theme={isTheme(theme) ? theme : undefined}>
      <body>
        <I18nProvider locale={locale}>
          <ThemeProvider initial={isTheme(theme) ? theme : null}>
            <ConversationsProvider>
              <UploadsProvider>
                <Shell>{children}</Shell>
              </UploadsProvider>
            </ConversationsProvider>
          </ThemeProvider>
        </I18nProvider>
      </body>
    </html>
  );
}
