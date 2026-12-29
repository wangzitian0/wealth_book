import type { Metadata, Viewport } from "next";

import { APPLY_CHOSEN_THEME } from "@/lib/theme";

import { Providers } from "./providers";

import "./globals.css";

export const metadata: Metadata = {
  title: "wealth_book",
  description: "Upload statement files, get right reports",
  appleWebApp: { capable: true, title: "wealth_book" },
};

export const viewport: Viewport = { width: "device-width", initialScale: 1, themeColor: "#7c3aed" };

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    // The script may put `data-theme` on it before React reads the page.
    <html lang="en" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: APPLY_CHOSEN_THEME }} />
      </head>
      <body>
        <Providers>{children}</Providers>
      </body>
    </html>
  );
}
