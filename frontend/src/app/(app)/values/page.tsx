"use client";

import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { ValueForm } from "@/components/values/ValueForm";
import { ValueList } from "@/components/values/ValueList";
import { useDeleteValuation, useSaveValuation, useValuations } from "@/lib/api/queries";

export default function ValuesPage() {
  const values = useValuations();
  const save = useSaveValuation();
  const remove = useDeleteValuation();
  const error = values.error ?? save.error ?? remove.error;
  return (
    <div className="space-y-4">
      <PageHeader
        title="Values"
        description="What no statement says: property, a loan, a pension, restricted stock. A value counts from its day until a newer one of the same name."
      />
      {error && <ErrorAlert message={error.message} />}
      {values.data ? (
        <>
          <ValueForm
            kinds={values.data.kinds}
            disabled={save.isPending}
            onSave={(typed, saved) => save.mutate(typed, { onSuccess: saved })}
          />
          <ValueList
            items={values.data.items}
            kinds={values.data.kinds}
            disabled={remove.isPending}
            onDelete={(id) => remove.mutate(id)}
          />
        </>
      ) : (
        !error && <Loading label="Loading your values" />
      )}
    </div>
  );
}
