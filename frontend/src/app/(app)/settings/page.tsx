"use client";

import { AiForm } from "@/components/settings/AiForm";
import { BaseCurrencyForm } from "@/components/settings/BaseCurrencyForm";
import { ReportingStandardForm } from "@/components/settings/ReportingStandardForm";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useSaveAi, useSaveBaseCurrency, useSaveReportingStandard, useSettings } from "@/lib/api/queries";

export default function SettingsPage() {
  const settings = useSettings();
  const save = useSaveBaseCurrency();
  const standard = useSaveReportingStandard();
  const saveAi = useSaveAi();
  const error = settings.error ?? save.error ?? standard.error ?? saveAi.error;
  return (
    <div className="space-y-4">
      <PageHeader title="Settings" />
      {error && <ErrorAlert message={error.message} />}
      {settings.data ? (
        <>
          <BaseCurrencyForm current={settings.data.base_currency} saving={save.isPending} onSave={save.mutate} />
          {save.isSuccess && <p className="text-sm">Saved. Your reports are in {save.data?.base_currency}.</p>}
          <ReportingStandardForm
            current={settings.data.reporting_standard}
            saving={standard.isPending}
            onSave={standard.mutate}
          />
          <AiForm current={settings.data} saving={saveAi.isPending} onSave={saveAi.mutate} />
          {saveAi.isSuccess && <p className="text-sm">Saved your AI settings.</p>}
        </>
      ) : (
        !error && <Loading label="Loading your settings" />
      )}
    </div>
  );
}
