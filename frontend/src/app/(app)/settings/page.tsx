"use client";

import { BaseCurrencyForm } from "@/components/settings/BaseCurrencyForm";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useSaveBaseCurrency, useSettings } from "@/lib/api/queries";

export default function SettingsPage() {
  const settings = useSettings();
  const save = useSaveBaseCurrency();
  const error = settings.error ?? save.error;
  return (
    <div className="space-y-4">
      <PageHeader title="Settings" />
      {error && <ErrorAlert message={error.message} />}
      {settings.data ? (
        <>
          <BaseCurrencyForm current={settings.data.base_currency} saving={save.isPending} onSave={save.mutate} />
          {save.isSuccess && <p className="text-sm">Saved. Your reports are in {save.data?.base_currency}.</p>}
        </>
      ) : (
        !error && <Loading label="Loading your settings" />
      )}
    </div>
  );
}
