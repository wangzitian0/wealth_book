"use client";

import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { ValueForm } from "@/components/values/ValueForm";
import { ValueList } from "@/components/values/ValueList";
import { useDeleteValuation, useSaveValuation, useSettings, useValuations } from "@/lib/api/queries";
import { day } from "@/lib/format";

export default function ValuesPage() {
  const values = useValuations();
  const settings = useSettings();
  const save = useSaveValuation();
  const remove = useDeleteValuation();
  const error = values.error ?? settings.error ?? save.error ?? remove.error;

  function confirmDelete(value: { id: string; name: string; day: string }) {
    if (window.confirm(`Delete ${value.name} of ${day(value.day)}? It leaves your books and reports.`))
      remove.mutate(value.id);
  }
  return (
    <div className="space-y-4">
      <PageHeader
        title="Values"
        description="What no statement says: property, a loan, a pension, restricted stock. A value counts from its day until a newer one of the same name."
      />
      {error && <ErrorAlert message={error.message} />}
      {values.data && settings.data ? (
        <>
          <ValueForm
            kinds={values.data.kinds}
            base={settings.data.base_currency}
            disabled={save.isPending}
            onSave={(typed, saved) => save.mutate(typed, { onSuccess: saved })}
          />
          <ValueList
            items={values.data.items}
            kinds={values.data.kinds}
            disabled={remove.isPending}
            onDelete={confirmDelete}
          />
        </>
      ) : (
        !error && <Loading label="Loading your values" />
      )}
    </div>
  );
}
