"use client";

import { Moon, Sun } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { chooseTheme, shownTheme } from "@/lib/theme";

/** One click to the other theme. It is in the frame of the signed-in pages, which only a browser draws. A phone and a
 * `folded` sidebar show its icon alone. */
export function ThemeSwitch({ folded }: { folded: boolean }) {
  const t = useTranslations("app.theme");
  const [shown, setShown] = useState(shownTheme);
  const other = shown === "dark" ? "light" : "dark";
  const Icon = other === "dark" ? Moon : Sun;
  return (
    <button
      type="button"
      className="btn-secondary shrink-0 py-1 text-sm"
      onClick={() => {
        chooseTheme(other);
        setShown(other);
      }}
    >
      <Icon className={`mx-auto h-4 w-4 ${folded ? "" : "md:hidden"}`} />
      <span className={`sr-only ${folded ? "" : "md:not-sr-only"}`}>{t(other)}</span>
    </button>
  );
}
