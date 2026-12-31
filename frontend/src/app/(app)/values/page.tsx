"use client";

import { useTranslations } from "next-intl";

import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { ValueForm } from "@/components/values/ValueForm";
import { ValueList } from "@/components/values/ValueList";
import { useDeleteValuation, useSaveValuation, useSettings, useValuations } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";

export default function ValuesPage() {
  const t = useTranslations("wealth.values");
  const dates = useDates();
  const values = useValuations();
  const settings = useSettings();
  const save = useSaveValuation();
  const remove = useDeleteValuation();
  const error = values.error ?? settings.error ?? save.error ?? remove.error;

  function confirmDelete(value: { id: string; name: string; day: string }) {
    if (window.confirm(t("confirmDelete", { name: value.name, day: dates.day(value.day) })))
      remove.mutate(value.id);
  }
  return (
    <div className="space-y-4">
      <PageHeader title={t("title")} description={t("description")} />
      {error && <ErrorAlert message={error.message} />}
      {values.data && settings.data ? (
        <>
          <ValueForm
            kinds={values.data.kinds}
            base={settings.data.base_currency}
            disabled={save.isPending}
            onSave={(typed, saved) => save.mutate(typed, { onSuccess: saved })}
          />
          <ValueList items={values.data.items} disabled={remove.isPending} onDelete={confirmDelete} />
        </>
      ) : (
        !error && <Loading label={t("loading")} />
      )}
    </div>
  );
}
