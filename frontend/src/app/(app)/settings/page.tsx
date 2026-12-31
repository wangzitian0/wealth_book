"use client";

// The preferences as rows that say how each stands. A row opens what changes it; the price switch turns in place.

import { useLocale, useTranslations } from "next-intl";
import { useCallback, useState } from "react";

import { Item } from "@/components/more/Item";
import { AiForm } from "@/components/settings/AiForm";
import { BaseCurrencyForm } from "@/components/settings/BaseCurrencyForm";
import { LanguageSwitch } from "@/components/settings/LanguageSwitch";
import { StandardForm } from "@/components/settings/StandardForm";
import { Sheet } from "@/components/Sheet";
import { ThemeSwitch } from "@/components/ThemeSwitch";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useSaveMarket } from "@/lib/api/pages";
import { useSaveAi, useSaveBaseCurrency, useSaveStandard, useSettings } from "@/lib/api/queries";

type Open = "language" | "currency" | "standard" | "ai";

export default function SettingsPage() {
  const t = useTranslations("app");
  const market = useTranslations("pages.market");
  const locale = useLocale();
  const settings = useSettings();
  const save = useSaveBaseCurrency();
  const saveAi = useSaveAi();
  const saveMarket = useSaveMarket();
  const saveStandard = useSaveStandard();
  const [open, setOpen] = useState<Open>();
  const close = useCallback(() => setOpen(undefined), []);
  const error = settings.error ?? save.error ?? saveAi.error ?? saveMarket.error ?? saveStandard.error;
  const data = settings.data;
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.settings")} />
      {error && !open && <ErrorAlert message={error.message} />}
      {!data && !error && <Loading label={t("settings.loading")} />}
      <ul className="card divide-y overflow-hidden">
        {/* Of this browser, not of the books: it is there also where the settings could not be read. */}
        <li>
          <Item title={t("language")} value={t(`languages.${locale as "en" | "zh"}`)} onClick={() => setOpen("language")} />
        </li>
        {data && (
          <>
            <li>
              <Item
                title={t("settings.baseCurrency")}
                sub={t("settings.baseCurrencySub")}
                value={data.base_currency}
                onClick={() => setOpen("currency")}
              />
            </li>
            <li>
              <Item
                title={market("fetch")}
                sub={market("sub")}
                value={t(data.fetch_prices ? "settings.on" : "settings.off")}
                checked={data.fetch_prices}
                disabled={saveMarket.isPending}
                onClick={() => saveMarket.mutate(!data.fetch_prices)}
              />
            </li>
            <li>
              <Item
                title={t("settings.standard")}
                value={t(`settings.standards.${data.accounting_standard}`)}
                onClick={() => setOpen("standard")}
              />
            </li>
            <li>
              <Item
                title={t("settings.ai")}
                sub={t("settings.aiSub")}
                value={t(data.ai_classification ? "settings.on" : "settings.off")}
                onClick={() => setOpen("ai")}
              />
            </li>
          </>
        )}
      </ul>
      {/* The sidebar of a wider screen has it. */}
      <div className="md:hidden">
        <ThemeSwitch />
      </div>
      {open === "language" && (
        <Sheet title={t("language")} onClose={close}>
          <LanguageSwitch />
        </Sheet>
      )}
      {open && open !== "language" && data && (
        <Sheet
          title={t(open === "currency" ? "settings.baseCurrency" : open === "standard" ? "settings.standard" : "settings.ai")}
          onClose={close}
        >
          {error && <ErrorAlert message={error.message} />}
          {open === "currency" && (
            <>
              <BaseCurrencyForm
                current={data.base_currency}
                byDefault={data.default_currency}
                saving={save.isPending}
                onSave={save.mutate}
              />
              {save.isSuccess && <p className="mt-3 text-sm">{t("settings.saved", { currency: save.data.base_currency })}</p>}
            </>
          )}
          {open === "standard" && (
            <StandardForm current={data.accounting_standard} saving={saveStandard.isPending} onSave={saveStandard.mutate} />
          )}
          {open === "ai" && (
            <>
              <AiForm current={data} saving={saveAi.isPending} onSave={saveAi.mutate} />
              {saveAi.isSuccess && <p className="mt-3 text-sm">{t("settings.savedAi")}</p>}
            </>
          )}
        </Sheet>
      )}
    </div>
  );
}
