"use client";

// The exchange rates: of each currency in use, what prices today, its closes, and a day's close set by hand.

import { useTranslations } from "next-intl";

import { CurrencyCard } from "@/components/rates/CurrencyCard";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useExchangeRates, useSaveRate } from "@/lib/api/queries";

export default function RatesPage() {
  const t = useTranslations("wealth.rates");
  const rates = useExchangeRates();
  const save = useSaveRate();
  const error = rates.error ?? save.error;
  return (
    <div className="space-y-4">
      <PageHeader title={t("title")} description={rates.data && t("description", { currency: rates.data.currency })} />
      {error && <ErrorAlert message={error.message} />}
      {!rates.data ? (
        !error && <Loading label={t("loading")} />
      ) : rates.data.items.length === 0 ? (
        <p className="card p-8 text-center text-sm text-content-muted">{t("none")}</p>
      ) : (
        rates.data.items.map((of) => (
          <CurrencyCard
            key={of.currency}
            of={of}
            base={rates.data.currency}
            disabled={save.isPending}
            onSave={(rate, saved) => save.mutate(rate, { onSuccess: saved })}
          />
        ))
      )}
    </div>
  );
}
