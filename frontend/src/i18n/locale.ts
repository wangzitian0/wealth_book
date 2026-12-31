// The two languages of the pages. A person's choice is kept in a cookie, so that the server renders the page in it.

export const LOCALES = ["en", "zh"] as const;
export type Locale = (typeof LOCALES)[number];
export const LOCALE_COOKIE = "locale";

/** What a person chose, else what their browser asks for: Chinese where it reads Chinese first, else English. */
export function localeOf(chosen: string | undefined, accepted: string | null): Locale {
  if (LOCALES.includes(chosen as Locale)) return chosen as Locale;
  return accepted?.trim().toLowerCase().startsWith("zh") ? "zh" : "en";
}

/** Keep the choice in this browser, and show the page in it. */
export function chooseLocale(locale: Locale) {
  document.cookie = `${LOCALE_COOKIE}=${locale}; path=/; max-age=31536000; samesite=lax`;
  location.reload();
}
