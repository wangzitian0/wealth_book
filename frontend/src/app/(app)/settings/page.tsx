"use client";

import { AiForm } from "@/components/settings/AiForm";
import { BaseCurrencyForm } from "@/components/settings/BaseCurrencyForm";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useSaveAi, useSaveBaseCurrency, useSettings } from "@/lib/api/queries";

export default function SettingsPage() {
  const settings = useSettings();
  const save = useSaveBaseCurrency();
  const saveAi = useSaveAi();
  const error = settings.error ?? save.error ?? saveAi.error;
  return (
    <div className="space-y-4">
      <PageHeader title="Settings" />
      {error && <ErrorAlert message={error.message} />}
      {settings.data ? (
        <>
          <BaseCurrencyForm current={settings.data.base_currency} saving={save.isPending} onSave={save.mutate} />
          {save.isSuccess && <p className="text-sm">Saved. Your reports are in {save.data?.base_currency}.</p>}
          <AiForm current={settings.data} saving={saveAi.isPending} onSave={saveAi.mutate} />
          {saveAi.isSuccess && <p className="text-sm">Saved your AI settings.</p>}
        </>
      ) : (
        !error && <Loading label="Loading your settings" />
      )}
    </div>
  );
}
