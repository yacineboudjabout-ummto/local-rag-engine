import type { Metadata, Viewport } from "next";
import type { ReactNode } from "react";
import { Nav } from "@/components/shell/nav";
import "./globals.css";

export const metadata: Metadata = {
  title: { default: "Local RAG Engine", template: "%s | Local RAG Engine" },
  description: "Hybrid search, cited answers and retrieval evaluation on your own machine.",
};

export const viewport: Viewport = { themeColor: "#14181b" };

// Applied before the first paint, so a saved light theme does not flash dark.
const THEME_SCRIPT = `try{if(localStorage.getItem("rag.theme")==="light")document.documentElement.dataset.theme="light"}catch{}`;

export default function RootLayout({ children }: { children: ReactNode }) {
  return (
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_SCRIPT }} />
      </head>
      <body>
        <div className="lg:flex">
          <Nav />
          <main className="mx-auto w-full max-w-6xl min-w-0 px-4 py-8 sm:px-8">{children}</main>
        </div>
      </body>
    </html>
  );
}
