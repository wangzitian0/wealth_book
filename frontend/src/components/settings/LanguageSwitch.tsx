import { useLocale, useTranslations } from "next-intl";

import { chooseLocale, type Locale, LOCALES } from "@/i18n/locale";

// Each language is named in itself, in both: who cannot read the page finds their own.
const NAMES: Record<Locale, string> = { en: "English", zh: "中文" };

/** The two languages of the pages, and which one is shown. */
export function LanguageSwitch() {
  const t = useTranslations("app");
  const locale = useLocale();
  return (
    <div role="group" aria-label={t("language")} className="flex gap-1">
      {LOCALES.map((of) => (
        <button
          key={of}
          type="button"
          lang={of === "zh" ? "zh-CN" : "en"}
          aria-pressed={of === locale}
          className={`rounded-md px-3 py-1 text-sm ${
            of === locale ? "bg-accent-muted font-medium text-accent" : "text-content-muted hover:bg-surface-muted"
          }`}
          onClick={() => chooseLocale(of)}
        >
          {NAMES[of]}
        </button>
      ))}
    </div>
  );
}
