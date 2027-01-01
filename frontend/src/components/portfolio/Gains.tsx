// What is held, what was paid for it and what it has gained since. A newer price is typed here.

import { useTranslations } from "next-intl";

import { grouped, ungrouped } from "@/lib/amount";
import type { Holdings, Price, TradeList } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { useNames } from "@/lib/names";
import { money, plain, signed } from "@/lib/format";
import { dayBefore } from "@/lib/period";

import { Lots } from "./Lots";

interface Props {
  report: Holdings;
  lots: TradeList["lots"];
  sold: TradeList["sold"];
  showDisposed: boolean;
  disabled: boolean;
  onPrice: (price: Price, saved: () => void) => void;
}

function Gain({ gain, percent, currency }: { gain: string; percent: string | null; currency: string }) {
  return (
    <span className="tabular-nums">
      {signed(gain, currency)}
      {percent !== null && ` (${percent}%)`}
    </span>
  );
}

export function Gains({ report, lots, sold, showDisposed, disabled, onPrice }: Props) {
  const t = useTranslations("wealth.gains");
  const dates = useDates();
  const names = useNames();
  const { currency, holdings } = report;
  const symbols = new Map(holdings.map((of) => [of.symbol ?? of.name ?? "", of.currency]));
  return (
    <section aria-label={t("label")} className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("title", { currency })}</h2>
      {holdings.length === 0 && <p className="px-4 py-2 text-sm text-content-muted">{t("empty")}</p>}
      <ul className="divide-y">
        {holdings.map((of) => (
          <li key={`${of.account_id} ${of.symbol ?? of.name} ${of.currency}`} className="space-y-1 px-4 py-3 text-sm">
            <p className="flex items-start justify-between gap-3">
              <span className="min-w-0 break-words">
                <span className="font-medium">{of.symbol ?? of.name}</span>
                <span className="block text-xs text-content-muted">
                  {names.account(of.account)}
                  {of.price !== null &&
                    ` · ${t("price", { price: plain(of.price), currency: of.currency, day: dates.day(of.price_date), from: of.price_source })}`}
                </span>
                {of.file_id && (
                  <a href={`/api/files/${of.file_id}/content`} className="text-xs text-accent hover:underline">
                    {t("listOf", { day: dates.day(of.statement_date) })}
                  </a>
                )}
                {of.stale && <span className="badge-warning ml-2">{t("stale")}</span>}
              </span>
              <span className="shrink-0 tabular-nums">
                {of.amount === null ? t("noValue") : money(of.amount, currency)}
              </span>
            </p>
            <p className="flex flex-wrap items-center justify-between gap-2 text-content-muted">
              <span>{of.cost_amount === null ? t("noCost") : t("cost", { amount: money(of.cost_amount, currency) })}</span>
              {of.gain !== null && <Gain gain={of.gain} percent={of.gain_percent} currency={currency} />}
            </p>
            <Lots symbol={of.symbol ?? of.name ?? ""} lots={lots} sold={sold} />
          </li>
        ))}
      </ul>
      {showDisposed && (
        <div className="border-t">
          <h3 className="px-4 pt-3 text-xs font-semibold text-content-muted">{t("disposed")}</h3>
          {report.disposed?.length === 0 && <p className="px-4 py-2 text-sm text-content-muted">{t("noneDisposed")}</p>}
          <ul aria-label={t("disposedPositions")} className="divide-y">
            {report.disposed?.map((of) => (
              <li key={`${of.account} ${of.symbol} ${of.currency}`} className="space-y-1 px-4 py-3 text-sm">
                <p className="flex items-start justify-between gap-3">
                  <span className="min-w-0 break-words">
                    <span className="font-medium">{of.symbol}</span>
                    <span className="block text-xs text-content-muted">
                      {of.account ? `${of.account} · ` : ""}
                      {t("held", { from: dates.day(of.acquired), to: dates.day(of.disposed) })}
                    </span>
                  </span>
                  <span className="shrink-0 tabular-nums">
                    {t("units", { units: plain(of.units) })}
                    <span className="block text-xs text-content-muted">
                      {of.cost === null ? t("noCost") : t("cost", { amount: money(of.cost, of.currency) })}
                    </span>
                  </span>
                </p>
                <Lots symbol={of.symbol} lots={lots} sold={sold} />
              </li>
            ))}
          </ul>
        </div>
      )}
      {holdings.length > 0 && (
        <p className="flex flex-wrap items-center justify-between gap-2 border-t px-4 py-2 text-sm font-semibold">
          <span>{t("total")}</span>
          {report.total_gain === null ? (
            <span className="font-normal text-content-muted">
              {t("unknown", { without: report.without_cost, count: holdings.length })}
            </span>
          ) : (
            <Gain gain={report.total_gain} percent={report.total_gain_percent} currency={currency} />
          )}
        </p>
      )}
      {holdings.length > 0 && (
        <form
          aria-label={t("priceForm")}
          className="flex flex-wrap items-end gap-2 border-t px-4 py-3 text-sm"
          onSubmit={(event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const said = Object.fromEntries(new FormData(form)) as Record<string, string>;
            const price = {
              ...(said as unknown as Price),
              price: ungrouped(said.price),
              currency: said.currency.toUpperCase(),
            };
            onPrice(price, () => form.reset());
          }}
        >
          <fieldset disabled={disabled} className="contents">
            <label className="grid gap-1">
              <span className="text-xs text-content-muted">{t("priceOf")}</span>
              <select
                name="symbol"
                required
                className="input"
                onChange={(event) => {
                  const field = event.currentTarget.form?.elements.namedItem("currency") as HTMLInputElement;
                  field.value = symbols.get(event.currentTarget.value) ?? "";
                }}
              >
                {[...symbols.keys()].map((symbol) => (
                  <option key={symbol} value={symbol}>
                    {symbol}
                  </option>
                ))}
              </select>
            </label>
            <label className="grid gap-1">
              <span className="text-xs text-content-muted">{t("oneUnit")}</span>
              <input name="price" required inputMode="decimal" pattern={grouped(8)} className="input w-28" />
            </label>
            <label className="grid gap-1">
              <span className="text-xs text-content-muted">{t("currency")}</span>
              <input
                name="currency"
                required
                maxLength={3}
                defaultValue={[...symbols.values()][0]}
                className="input w-20 uppercase"
              />
            </label>
            <label className="grid gap-1">
              <span className="text-xs text-content-muted">{t("on")}</span>
              <input type="date" name="day" required defaultValue={dayBefore(report.as_of_date)} className="input" />
            </label>
            <button type="submit" className="btn-secondary">
              {t("save")}
            </button>
          </fieldset>
        </form>
      )}
    </section>
  );
}
