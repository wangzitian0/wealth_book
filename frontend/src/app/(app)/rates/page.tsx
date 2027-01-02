"use client";

// The exchange rates: the currencies in use, each with what prices it today. A currency's page lists who uses it and its
// closes, and takes a day's close set by hand, which can be taken back.

import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { CurrencyRow, CurrencyView } from "@/components/rates/Currency";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useExchangeRates, useFetchPrices, useRemoveRate, useSaveRate } from "@/lib/api/queries";

function Rates() {
  const t = useTranslations("wealth.rates");
  const chosen = useSearchParams().get("currency");
  const rates = useExchangeRates();
  const save = useSaveRate();
  const remove = useRemoveRate();
  const asking = useFetchPrices(); // also has the server ask again for the closes that it did not get
  const error = rates.error ?? save.error ?? remove.error ?? asking.error;
  const base = rates.data?.currency;
  const one = rates.data?.items.find((of) => of.currency === chosen);
  return (
    <div className="space-y-4">
      <PageHeader title={chosen ? t("titleOf", { currency: chosen }) : t("title")} />
      {error && <ErrorAlert message={error.message} />}
      <button type="button" className="btn-secondary py-1 text-sm" disabled={asking.isPending} onClick={() => asking.mutate()}>
        {asking.isPending ? t("asking") : t("refresh")}
      </button>
      {!rates.data || !base ? (
        !error && <Loading label={t("loading")} />
      ) : chosen && one ? (
        <CurrencyView
          of={one}
          base={base}
          disabled={save.isPending || remove.isPending}
          reading={rates.isFetching}
          onSave={(rate, saved) => save.mutate(rate, { onSuccess: saved })}
          onRemove={(day, removed) => remove.mutate({ currency: one.currency, day }, { onSuccess: removed })}
        />
      ) : rates.data.items.length === 0 || chosen ? (
        <p className="card p-8 text-center text-sm text-content-muted">{t("none")}</p>
      ) : (
        <>
          <ul className="card divide-y">
            {rates.data.items.map((of) => (
              <CurrencyRow key={of.currency} of={of} />
            ))}
          </ul>
          <p className="text-xs text-content-muted">{t("description", { currency: base })}</p>
        </>
      )}
    </div>
  );
}

export default function RatesPage() {
  return (
    <Suspense>
      <Rates />
    </Suspense>
  );
}
