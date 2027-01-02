// One currency of the rates pages: its line of the list, and its own page of what prices it today, who uses it and its
// closes.

import { useLocale, useTranslations } from "next-intl";

import { Closes } from "@/components/assets/Closes";
import { StepChart } from "@/components/assets/StepChart";
import { Heading, Item } from "@/components/more/Item";
import { type ExchangeRates, type NewRate, useAccounts, useAssets } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, plain } from "@/lib/format";
import { pageOf } from "@/components/assets/asset";
import { useNames } from "@/lib/names";

type Currency = ExchangeRates["items"][number];

/** The close that prices today: its day, and who set it; or that there is none. */
function useCurrent(of: Currency) {
  const t = useTranslations("wealth.rates");
  const dates = useDates();
  if (!of.current) return t("noClose", { currency: of.currency });
  const source = t(of.current.stated ? "typed" : "fetched");
  return t("current", { day: dates.day(of.current.day), source });
}

/** `美元 USD` in Chinese; the code first where the words go the other way. */
function useCurrencyName(code: string) {
  const t = useTranslations("wealth.rates");
  const locale = useLocale();
  const name = new Intl.DisplayNames([locale], { type: "currency" }).of(code) ?? code;
  return t("named", { name, code });
}

function useUsedBy(of: Currency) {
  const t = useTranslations("wealth.rates");
  const names = useNames();
  return of.used_by.length > 0 ? t("usedBy", { list: of.used_by.map(names.account).join(t("separator")) }) : null;
}

export function CurrencyRow({ of }: { of: Currency }) {
  const current = useCurrent(of);
  const usedBy = useUsedBy(of);
  const name = useCurrencyName(of.currency);
  return (
    <li>
      <Item
        href={`/rates?currency=${of.currency}`}
        title={name}
        sub={[current, usedBy].filter(Boolean).join(" · ")}
        value={of.current ? plain(of.current.rate) : "—"}
      />
    </li>
  );
}

interface Props {
  of: Currency;
  /** The base currency: a rate is how much of it one unit of the currency is. */
  base: string;
  disabled: boolean;
  reading: boolean;
  onSave: (rate: NewRate, saved: () => void) => void;
  onRemove: (day: string, removed: () => void) => void;
}

export function CurrencyView({ of, base, disabled, reading, onSave, onRemove }: Props) {
  const t = useTranslations("wealth.rates");
  const current = useCurrent(of);
  const accounts = useAccounts();
  const label = useNames();
  const assets = useAssets();
  const oneUnit = t("oneUnit", { currency: of.currency, base });
  const history = [...of.closes].sort((a, b) => a.day.localeCompare(b.day));
  return (
    <>
      <section aria-label={of.currency} className="card px-3.5 py-3">
        <p className="flex justify-between gap-3 text-xs font-semibold text-content-muted">
          <span>{oneUnit}</span>
        </p>
        <p className="text-3xl font-bold tabular-nums">{of.current ? `${plain(of.current.rate)} ${base}` : "—"}</p>
        <p className="text-xs text-content-muted">{current}</p>
        <p className="text-xs text-content-muted">{t("rule")}</p>
      </section>
      {history.length > 1 && (
        <section aria-label={t("history")} className="card p-4">
          <StepChart
            days={history.map((close) => close.day)}
            panels={[{ name: t("rate"), values: history.map((close) => close.rate), said: plain }]}
          />
        </section>
      )}
      {of.used_by.length > 0 && (
        <>
          <Heading>{t("using")}</Heading>
          <ul className="card divide-y">
            {of.used_by.map((name) => {
              const account = accounts.data?.find((one) => one.name === name);
              const held = account?.balances.find((one) => one.currency === of.currency);
              // A thing that was added has its own page; any other name opens its account.
              const thing = assets.data?.items.find((one) => one.name === name);
              const href = thing ? pageOf(thing) : account && `/accounts?account=${account.id}`;
              return (
                <li key={name}>
                  <Item title={label.account(name)} value={held && money(held.amount, held.currency)} href={href} />
                </li>
              );
            })}
          </ul>
        </>
      )}
      <section aria-label={t("closes")}>
        <Closes
          label={t("setFor", { currency: of.currency })}
          add={t("add")}
          valueLabel={oneUnit}
          column={t("rate")}
          places={6}
          disabled={disabled}
          reading={reading}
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
