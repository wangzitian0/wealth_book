// A security: what is held of it in each account, the statements and trades that record it, and every price of it. A
// price that is typed here counts from its day.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { securityOf } from "@/components/assets/asset";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { grouped, ungrouped } from "@/lib/amount";
import { type StoredPrice, usePrices } from "@/lib/api/pages";
import { useFileHeaders, useFiles, useHoldings, useSavePrice, useTrades } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, plain } from "@/lib/format";
import { today } from "@/lib/period";

const unit = (price: string, currency: string) => `${currency} ${plain(price)}`;

function AddPrice({ symbol, currency }: { symbol: string; currency: string }) {
  const t = useTranslations("pages.assets");
  const save = useSavePrice();
  const [day, setDay] = useState(today);
  const [price, setPrice] = useState("");
  const [of, setOf] = useState(currency);
  const field = "flex min-w-0 flex-col gap-1 text-xs text-content-muted";
  return (
    <form
      aria-label={t("addPrice")}
      className="card grid grid-cols-1 gap-3 p-4 text-sm sm:grid-cols-3"
      onSubmit={(event) => {
        event.preventDefault();
        save.mutate({ symbol, day, currency: of.toUpperCase(), price: ungrouped(price) }, { onSuccess: () => setPrice("") });
      }}
    >
      <label className={field}>
        {t("priceDay")}
        <input type="date" required className="input py-1 text-sm" value={day} onChange={(e) => setDay(e.target.value)} />
      </label>
      <label className={field}>
        {t("priceValue")}
        <input
          required
          inputMode="decimal"
          pattern={grouped(8)}
          className="input py-1 text-right text-sm"
          value={price}
          onChange={(e) => setPrice(e.target.value)}
        />
      </label>
      <label className={field}>
        {t("priceCurrency")}
        <input
          required
          maxLength={3}
          className="input py-1 text-sm uppercase"
          value={of}
          onChange={(e) => setOf(e.target.value)}
        />
      </label>
      <div className="space-y-2 sm:col-span-3">
        {save.error && <ErrorAlert message={save.error.message} />}
        <button type="submit" disabled={save.isPending} className="btn-secondary w-full py-1.5 text-sm">
          {t("savePrice")}
        </button>
      </div>
    </form>
  );
}

interface Recorded {
  key: string;
  day: string;
  text: string;
  href: string;
  where: string;
}

export function Security({ symbol }: { symbol: string }) {
  const t = useTranslations("pages.assets");
  const dates = useDates();
  const holdings = useHoldings(today());
  const trades = useTrades(today());
  const files = useFiles();
  const headers = useFileHeaders(files.data);
  const stored = usePrices(symbol);
  const error = holdings.error ?? trades.error ?? files.error ?? headers.error ?? stored.error;
  if (!holdings.data || !trades.data || !files.data || !headers.data || !stored.data)
    return error ? <ErrorAlert message={error.message} /> : <Loading label={t("loading")} />;

  const held = holdings.data.holdings.filter((of) => securityOf(of) === symbol);
  const named = new Map(files.data.map((of) => [of.id, of.name]));
  // What the statements list of it: a record each, and the price that it prints.
  const listed = headers.data.flatMap((header) =>
    (header.listed?.holdings ?? [])
      .filter((of) => securityOf(of) === symbol)
      .map((of) => ({ header, of, day: header.listed?.on ?? header.end ?? "" })),
  );
  const own = trades.data.items.filter((of) => of.symbol === symbol);
  const records: Recorded[] = [
    ...listed.map(({ header, of, day }) => ({
      key: `${header.file_id} ${header.account_id} ${of.position}`,
      day,
      text: t("listed", { units: of.units ? plain(of.units) : "—" }),
      href: `/files/${header.file_id}`,
      where: named.get(header.file_id) ?? "",
    })),
    ...own.map((of) => ({
      key: of.id,
      day: of.day,
      text: t(of.side === "BUY" ? "bought" : "sold", { units: plain(of.units), price: unit(of.price, of.currency) }),
      href: "/portfolio",
      where: "",
    })),
  ].sort((a, b) => b.day.localeCompare(a.day));

  type Source = "statement" | "typed" | "market";
  const prices: { day: string; currency: string; price: string; source: Source }[] = [
    ...stored.data.map((of: StoredPrice) => ({ ...of, source: (of.stated ? "typed" : "market") as Source })),
    ...listed.flatMap(({ of, day }) =>
      of.price && of.currency && day ? [{ day, currency: of.currency, price: of.price, source: "statement" as const }] : [],
    ),
  ].sort((a, b) => b.day.localeCompare(a.day));

  if (held.length === 0 && records.length === 0 && prices.length === 0)
    return <p className="card p-8 text-center text-sm text-content-muted">{t("unknown")}</p>;
  const name = held[0]?.name ?? listed[0]?.of.name;
  return (
    <>
      <PageHeader title={name ?? symbol} description={name ? symbol : t("securities")} />
      {error && <ErrorAlert message={error.message} />}
      <section aria-label={t("value")} className="card divide-y">
        {held.length === 0 && <p className="px-4 py-3 text-sm text-content-muted">{t("units", { units: "0" })}</p>}
        {held.map((of) => (
          <div key={of.account_id} className="flex items-center justify-between gap-3 px-4 py-3">
            <p className="min-w-0 break-words text-sm">
              {of.account}
              <span className="block text-xs text-content-muted">
                {[
                  of.units && t("units", { units: plain(of.units) }),
                  of.price && t("price", { price: unit(of.price, of.currency), day: dates.day(of.price_date) }),
                ]
                  .filter(Boolean)
                  .join(" · ")}
              </span>
            </p>
            <p className="shrink-0 text-xl font-semibold tabular-nums">
              {of.amount ? money(of.amount, holdings.data.currency) : "—"}
            </p>
          </div>
        ))}
      </section>
      <section aria-label={t("records")} className="card">
        <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("records")}</h2>
        {records.length === 0 ? (
          <p className="px-4 py-3 text-sm text-content-muted">{t("noRecords")}</p>
        ) : (
          <ul className="divide-y">
            {records.map((of) => (
              <li key={of.key}>
                <Link href={of.href} className="block px-4 py-2 text-sm">
                  {of.text}
                  <span className="block text-xs text-content-muted">
                    {[of.day && dates.day(of.day), of.where].filter(Boolean).join(" · ")}
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        )}
      </section>
      <section aria-label={t("prices")} className="card">
        <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("prices")}</h2>
        {prices.length === 0 ? (
          <p className="px-4 py-3 text-sm text-content-muted">{t("noPrices")}</p>
        ) : (
          <ul className="divide-y">
            {prices.map((of, index) => (
              <li key={index} className="flex justify-between gap-3 px-4 py-2 text-sm">
                <span>
                  {dates.day(of.day)}
                  <span className="ml-2 text-xs text-content-muted">{t(`source.${of.source}`)}</span>
                </span>
                <span className="tabular-nums">{unit(of.price, of.currency)}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
      <AddPrice symbol={symbol} currency={held[0]?.currency ?? prices[0]?.currency ?? holdings.data.currency} />
      <Link href="/portfolio" className="block text-sm text-accent hover:underline">
        {t("recordTrade")} ›
      </Link>
    </>
  );
}
