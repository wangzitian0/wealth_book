// One currency of the rates pages: its line of the list, and its own page of what prices it today, who uses it and its
// closes.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { Closes } from "@/components/assets/Closes";
import type { ExchangeRates, NewRate } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { plain } from "@/lib/format";

type Currency = ExchangeRates["items"][number];

/** The close that prices today: its day, and who set it; or that there is none. */
function useCurrent(of: Currency) {
  const t = useTranslations("wealth.rates");
  const dates = useDates();
  if (!of.current) return t("noClose", { currency: of.currency });
  const source = t(of.current.stated ? "typed" : "fetched");
  return t("current", { day: dates.day(of.current.day), source });
}

function useUsedBy(of: Currency) {
  const t = useTranslations("wealth.rates");
  return of.used_by.length > 0 ? t("usedBy", { list: of.used_by.join(t("separator")) }) : null;
}

export function CurrencyRow({ of }: { of: Currency }) {
  const current = useCurrent(of);
  const usedBy = useUsedBy(of);
  return (
    <li>
      <Link href={`/rates?currency=${of.currency}`} className="flex items-center justify-between gap-3 px-4 py-3 text-sm">
        <span className="min-w-0 break-words">
          <span className="font-medium">{of.currency}</span>
          <span className="block text-xs text-content-muted">{current}</span>
          {usedBy && <span className="block text-xs text-content-muted">{usedBy}</span>}
        </span>
        <span className="flex shrink-0 items-center gap-2">
          <span className="font-medium tabular-nums">{of.current ? plain(of.current.rate) : "—"}</span>
          <span aria-hidden="true" className="text-content-muted">
            ›
          </span>
        </span>
      </Link>
    </li>
  );
}

interface Props {
  of: Currency;
  /** The base currency: a rate is how much of it one unit of the currency is. */
  base: string;
  disabled: boolean;
  onSave: (rate: NewRate, saved: () => void) => void;
  onRemove: (day: string, removed: () => void) => void;
}

export function CurrencyView({ of, base, disabled, onSave, onRemove }: Props) {
  const t = useTranslations("wealth.rates");
  const current = useCurrent(of);
  const usedBy = useUsedBy(of);
  const oneUnit = t("oneUnit", { currency: of.currency, base });
  return (
    <>
      <section aria-label={of.currency} className="card px-4 py-3">
        <p className="text-xs text-content-muted">{oneUnit}</p>
        <p className="text-2xl font-semibold tabular-nums">{of.current ? `${plain(of.current.rate)} ${base}` : "—"}</p>
        <p className="text-xs text-content-muted">{current}</p>
        {usedBy && <p className="text-xs text-content-muted">{usedBy}</p>}
      </section>
      <section aria-label={t("closes")}>
        <Closes
          label={t("setFor", { currency: of.currency })}
          add={t("add")}
          valueLabel={oneUnit}
          column={t("rate")}
          places={6}
          disabled={disabled}
          rows={of.closes.map((close) => ({
            day: close.day,
            value: close.rate,
            source: t(close.stated ? "typed" : "fetched"),
            removable: close.stated,
          }))}
          remove={{ label: t("remove"), run: onRemove }}
          onSave={(said, saved) => onSave({ currency: of.currency, day: said.day, rate: said.value }, saved)}
        />
      </section>
    </>
  );
}
