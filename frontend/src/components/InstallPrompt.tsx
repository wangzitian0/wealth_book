import { useTranslations } from "next-intl";

import { useInstall } from "@/lib/install";

/** The offer to install the app, or on an iPhone how to do it. Nothing where there is neither. */
export function InstallPrompt() {
  const t = useTranslations("app.install");
  const { kind, install, dismiss } = useInstall();
  if (!kind) return null;
  const offered = kind === "offer";
  return (
    <section aria-label={t("region")} className="card mb-4 flex flex-wrap items-center gap-3 p-4 text-sm">
      <div className="min-w-48 flex-1">
        <p className="font-semibold">{offered ? t("offerTitle") : t("hintTitle")}</p>
        <p className="text-content-muted">{offered ? t("offer") : t("hint")}</p>
      </div>
      {offered && (
        <button type="button" className="btn-primary text-sm" onClick={() => void install()}>
          {t("install")}
        </button>
      )}
      <button type="button" className="btn-secondary text-sm" onClick={dismiss}>
        {t("later")}
      </button>
    </section>
  );
}
