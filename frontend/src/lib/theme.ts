// The theme of the pages: light or dark. It is the one of the device until the person chooses one; the choice stays in
// this browser. `globals.css` reads it from `data-theme` on the page.

export type Theme = "light" | "dark";

/** For the head of the page, so that a chosen theme is there from the first paint. */
export const APPLY_CHOSEN_THEME = `(function(){var t=localStorage.getItem("theme");if(t)document.documentElement.dataset.theme=t})()`;

export function shownTheme(): Theme {
  const chosen = document.documentElement.dataset.theme as Theme | undefined;
  return chosen ?? (matchMedia("(prefers-color-scheme: dark)").matches ? "dark" : "light");
}

export function chooseTheme(theme: Theme) {
  localStorage.setItem("theme", theme);
  document.documentElement.dataset.theme = theme;
}
