"use client";

import { useState } from "react";

import { chooseTheme, shownTheme } from "@/lib/theme";

/** One click to the other theme. It is in the frame of the signed-in pages, which only a browser draws. */
export function ThemeSwitch() {
  const [shown, setShown] = useState(shownTheme);
  const other = shown === "dark" ? "light" : "dark";
  return (
    <button
      type="button"
      className="btn-secondary shrink-0 py-1 text-sm"
      onClick={() => {
        chooseTheme(other);
        setShown(other);
      }}
    >
      {other === "dark" ? "Dark" : "Light"} mode
    </button>
  );
}
