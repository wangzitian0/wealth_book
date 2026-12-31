// A thing whose value a person types: its newest value, every value that was typed of it, and a newer one.

import { useTranslations } from "next-intl";

import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { ValueForm } from "@/components/values/ValueForm";
import { ValueList } from "@/components/values/ValueList";
import { useDeleteValuation, useSaveValuation, useSettings, useValuations } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useNames } from "@/lib/names";

export function Thing({ kind, name }: { kind: string; name: string }) {
  const t = useTranslations("pages.assets");
  const values = useTranslations("wealth.values");
  const names = useNames();
  const dates = useDates();
  const typed = useValuations();
  const settings = useSettings();
  const save = useSaveValuation();
  const remove = useDeleteValuation();
  const error = typed.error ?? settings.error ?? save.error ?? remove.error;
  const records = typed.data?.items.filter((of) => of.kind === kind && of.name === name) ?? [];
  const newest = records[0];

  function confirmDelete(value: { id: string; name: string; day: string }) {
    if (window.confirm(values("confirmDelete", { name: value.name, day: dates.day(value.day) })))
      remove.mutate(value.id);
  }
  if (!typed.data || !settings.data) return error ? <ErrorAlert message={error.message} /> : <Loading label={t("loading")} />;
  return (
    <>
      <PageHeader title={name} description={names.kind(kind)} />
      {error && <ErrorAlert message={error.message} />}
      {newest ? (
        <>
          <section aria-label={t("value")} className="card px-4 py-3">
            <p className="text-2xl font-semibold tabular-nums">{money(newest.value, newest.currency)}</p>
            <p className="text-xs text-content-muted">{dates.day(newest.day)}</p>
          </section>
          <h2 className="text-sm font-semibold">{t("records")}</h2>
          <ValueList items={records} disabled={remove.isPending} onDelete={confirmDelete} />
          <ValueForm
            key={newest.id}
            kinds={typed.data.kinds}
            base={settings.data.base_currency}
            of={newest}
            disabled={save.isPending}
            onSave={(value, saved) => save.mutate(value, { onSuccess: saved })}
          />
        </>
      ) : (
        <p className="card p-8 text-center text-sm text-content-muted">{t("unknown")}</p>
      )}
    </>
  );
}
