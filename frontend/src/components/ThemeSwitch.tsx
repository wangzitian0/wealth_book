"use client";

import { Moon, Sun } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { chooseTheme, shownTheme } from "@/lib/theme";

/** One click to the other theme. It is in the sidebar, which a `folded` one shows as its icon alone, and on the page of
 * the preferences of a phone: both are only drawn in a browser. */
export function ThemeSwitch({ folded = false }: { folded?: boolean }) {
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
      {folded && <Icon className="mx-auto h-4 w-4" />}
      <span className={folded ? "sr-only" : ""}>{t(other)}</span>
    </button>
  );
}
