"use client";

import { useTranslations } from "next-intl";

import { AiForm } from "@/components/settings/AiForm";
import { BaseCurrencyForm } from "@/components/settings/BaseCurrencyForm";
import { LanguageSwitch } from "@/components/settings/LanguageSwitch";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useSaveAi, useSaveBaseCurrency, useSettings } from "@/lib/api/queries";

export default function SettingsPage() {
  const t = useTranslations("app");
  const settings = useSettings();
  const save = useSaveBaseCurrency();
  const saveAi = useSaveAi();
  const error = settings.error ?? save.error ?? saveAi.error;
  return (
    <div className="space-y-4">
      <PageHeader title={t("nav.settings")} />
      {error && <ErrorAlert message={error.message} />}
      {settings.data ? (
        <>
          <BaseCurrencyForm current={settings.data.base_currency} saving={save.isPending} onSave={save.mutate} />
          {save.isSuccess && <p className="text-sm">{t("settings.saved", { currency: save.data.base_currency })}</p>}
          <AiForm current={settings.data} saving={saveAi.isPending} onSave={saveAi.mutate} />
          {saveAi.isSuccess && <p className="text-sm">{t("settings.savedAi")}</p>}
        </>
      ) : (
        !error && <Loading label={t("settings.loading")} />
      )}
      {/* Of this browser, not of the books: it is there also where the settings could not be read. */}
      <div className="card space-y-3 p-4 text-sm">
        <p className="font-medium">{t("language")}</p>
        <LanguageSwitch />
      </div>
    </div>
  );
}
