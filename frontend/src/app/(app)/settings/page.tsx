"use client";

import { useTranslations } from "next-intl";

import { AiForm } from "@/components/settings/AiForm";
import { BaseCurrencyForm } from "@/components/settings/BaseCurrencyForm";
import { LanguageSwitch } from "@/components/settings/LanguageSwitch";
import { MarketForm } from "@/components/settings/MarketForm";
import { StandardForm } from "@/components/settings/StandardForm";
import { ThemeSwitch } from "@/components/ThemeSwitch";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useSaveMarket } from "@/lib/api/pages";
import { useSaveAi, useSaveBaseCurrency, useSaveStandard, useSettings } from "@/lib/api/queries";

export default function SettingsPage() {
  const t = useTranslations("app");
  const settings = useSettings();
  const save = useSaveBaseCurrency();
  const saveAi = useSaveAi();
  const saveMarket = useSaveMarket();
  const saveStandard = useSaveStandard();
  const error = settings.error ?? save.error ?? saveAi.error ?? saveMarket.error ?? saveStandard.error;
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.settings")} />
      {error && <ErrorAlert message={error.message} />}
      {/* Of this browser, not of the books: it is there also where the settings could not be read. */}
      <div className="card space-y-3 p-4 text-sm">
        <p className="font-medium">{t("language")}</p>
        <LanguageSwitch />
        {/* The sidebar of a wider screen has it. */}
        <div className="md:hidden">
          <ThemeSwitch />
        </div>
      </div>
      {settings.data ? (
        <>
          <BaseCurrencyForm
            current={settings.data.base_currency}
            byDefault={settings.data.default_currency}
            saving={save.isPending}
            onSave={save.mutate}
          />
          {save.isSuccess && <p className="text-sm">{t("settings.saved", { currency: save.data.base_currency })}</p>}
          <StandardForm
            current={settings.data.accounting_standard}
            saving={saveStandard.isPending}
            onSave={saveStandard.mutate}
          />
          <AiForm current={settings.data} saving={saveAi.isPending} onSave={saveAi.mutate} />
          {saveAi.isSuccess && <p className="text-sm">{t("settings.savedAi")}</p>}
          <MarketForm on={settings.data.fetch_prices} saving={saveMarket.isPending} onSave={saveMarket.mutate} />
        </>
      ) : (
        !error && <Loading label={t("settings.loading")} />
      )}
    </div>
  );
}
