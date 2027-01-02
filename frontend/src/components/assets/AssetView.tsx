// One asset: what it is worth, what it was worth and how much of it was held over time, and the records that say so. A
// price or a value that no statement says is typed here.

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { addedKind, MONEY_KINDS, valueKind } from "@/components/assets/asset";
import { Closes } from "@/components/assets/Closes";
import { MoveForm } from "@/components/assets/MoveForm";
import { StepChart } from "@/components/assets/StepChart";
import { Chips } from "@/components/Chips";
import { TradeForm } from "@/components/portfolio/Trades";
import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { ValueForm } from "@/components/values/ValueForm";
import {
  type Asset,
  type AssetAsked,
  useAccounts,
  useAsset,
  useDeleteTrade,
  useDeleteValuation,
  useFiles,
  useSavePrice,
  useSaveTrade,
  useSaveValuation,
  useSetUse,
  useTrades,
  useValuations,
} from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, plain } from "@/lib/format";
import { useNames } from "@/lib/names";
import { today } from "@/lib/period";

type AssetRecord = Asset["records"][number];

/** What one kind of thing is called: one that can be added, or that of a typed value. */
export function useKindName() {
  const t = useTranslations("pages.assets.kinds");
  const names = useNames();
  return (kind: string) => {
    const added = addedKind(kind);
    return added ? t(added) : names.kind(kind);
  };
}

/** What a thing is worth, in its own money and, of another currency, in that of the books. */
function Worth({ of }: { of: Asset }) {
  const t = useTranslations("pages.assets");
  const dates = useDates();
  const kindName = useKindName();
  const own = of.native_amount !== null && of.source_currency !== of.currency;
  return (
    <section aria-label={t("value")} className="card px-4 py-3">
      <p className="flex justify-between gap-3 text-xs text-content-muted">
        <span>{[kindName(of.kind), of.symbol !== of.name && of.symbol].filter(Boolean).join(" · ")}</span>
        {of.price_source && <span>{t(`source.${of.price_source}`)}</span>}
      </p>
      <p className="text-2xl font-semibold tabular-nums">
        {own ? money(of.native_amount!, of.source_currency) : of.amount === null ? "—" : money(of.amount, of.currency)}
      </p>
      {own && of.amount !== null && (
        <p className="text-xs text-content-muted">
          {t("worthIn", { amount: money(of.amount, of.currency) })}
          {of.rate && of.rate_day && (
            <>
              {" · "}
              <Link href={`/rates?currency=${of.source_currency}`} className="text-accent hover:underline">
                {t("rateOf", { rate: plain(of.rate), day: dates.day(of.rate_day) })}
              </Link>
            </>
          )}
        </p>
      )}
      <p className="text-xs text-content-muted">
        {of.units !== null && of.price !== null
          ? t("unitsAt", {
              units: plain(of.units),
              price: `${of.source_currency} ${plain(of.price)}`,
              day: dates.day(of.price_day!),
            })
          : MONEY_KINDS.includes(of.kind)
            ? t(of.kind === "money_lent" ? "outstanding" : "principal")
            : of.price_day && dates.day(of.price_day)}
      </p>
    </section>
  );
}

function History({ of }: { of: Asset }) {
  const t = useTranslations("pages.assets");
  if (of.series.length === 0) return null;
  return (
    <section aria-label={t("history")} className="card p-4">
      <StepChart
        days={of.series.map((point) => point.day)}
        panels={[
          {
            name: t("totalValue"),
            values: of.series.map((point) => point.native_amount),
            said: (value) => money(value, of.source_currency),
          },
          ...(of.symbol
            ? [{ name: t("heldUnits"), values: of.series.map((point) => point.units ?? "0"), said: plain }]
            : []),
        ]}
      />
    </section>
  );
}

/** How a record came to be: from a statement, matched to a payment, had before, or still to be matched. */
function Tag({ of }: { of: AssetRecord }) {
  const t = useTranslations("pages.assets.tag");
  return <span className={of.origin === "to_match" ? "badge-warning" : "badge-muted"}>{t(of.origin)}</span>;
}

/** A thing that was added, or that values were typed of: its records, and what adds one. */
function Thing({ of }: { of: Asset }) {
  const t = useTranslations("pages.assets");
  const values = useTranslations("wealth.values");
  const dates = useDates();
  const names = useNames();
  const typed = useValuations();
  const save = useSaveValuation();
  const remove = useDeleteValuation();
  const use = useSetUse();
  const router = useRouter();
  const [adding, setAdding] = useState<"value" | "out" | "back">();
  const [waits, setWaits] = useState(false);
  const money_ = MONEY_KINDS.includes(of.kind);
  const error = typed.error ?? save.error ?? remove.error ?? use.error;
  const verb = of.kind === "money_lent" ? "lent" : "deposit";

  function confirmDelete(id: string, day: string) {
    if (!window.confirm(values("confirmDelete", { name: of.name, day: dates.day(day) }))) return;
    // With its last record a thing that only typed values spoke of is gone, and so is its page.
    const last = !of.account_id && of.records.length === 1;
    remove.mutate(id, { onSuccess: () => last && router.push("/assets") });
  }

  return (
    <>
      {error && <ErrorAlert message={error.message} />}
      {of.let !== null && (
        <section aria-label={t("use.title")} className="card space-y-2 px-4 py-3">
          <Chips
            label={t("use.title")}
            options={[
              ["own", t("use.own")],
              ["let", t("use.let")],
            ]}
            value={of.let ? "let" : "own"}
            disabled={use.isPending}
            onChange={(chosen) => use.mutate({ name: of.name, let: chosen === "let" })}
          />
          <p className="text-xs text-content-muted">{t(of.let ? "use.letAbout" : "use.ownAbout")}</p>
        </section>
      )}
      <History of={of} />
      {waits && (
        <p role="status" className="alert-warning">
          {t.rich("waits", {
            link: (words) => (
              <Link href="/todo" className="underline">
                {words}
              </Link>
            ),
          })}
        </p>
      )}
      {money_ && of.account_id ? (
        <div className="grid grid-cols-2 gap-3">
          {(["out", "back"] as const).map((way) => (
            <button key={way} type="button" className="btn-secondary py-1.5 text-sm" onClick={() => setAdding(way)}>
              ＋ {t(`move.${verb}.${way}`)}
            </button>
          ))}
        </div>
      ) : (
        !money_ && (
          <button type="button" className="btn-secondary w-full py-1.5 text-sm" onClick={() => setAdding("value")}>
            ＋ {t("addValue")}
          </button>
        )
      )}
      <section aria-label={t("records")} className="card">
        <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("records")}</h2>
        {of.records.length === 0 ? (
          <p className="px-4 py-3 text-sm text-content-muted">{t("noRecords")}</p>
        ) : (
          <ul className="divide-y">
            {of.records.map((record) => {
              const said = typed.data?.items.find((value) => value.id === record.valuation_id);
              const way = record.side === "SELL" ? "back" : "out";
              const what =
                record.side === null
                  ? t("what.valued")
                  : money_
                    ? t(`move.${verb}.${way}`)
                    : t(record.side === "SELL" ? "what.returned" : "what.added");
              const title = `${what} ${dates.day(record.day)}`;
              return (
                <li
                  key={record.valuation_id ?? record.transaction_id}
                  className="flex items-start justify-between gap-3 px-4 py-2 text-sm"
                >
                  <span className="min-w-0 break-words">
                    {record.transaction_id ? (
                      <Link href={`/transactions/${record.transaction_id}`} className="hover:underline">
                        {title}
                      </Link>
                    ) : (
                      title
                    )}
                    {said && (
                      <span className="block text-xs text-content-muted">
                        {[names.kind(said.kind), said.source && values("from", { source: said.source }), said.note]
                          .filter(Boolean)
                          .join(" · ")}
                      </span>
                    )}
                    {said?.evidence_sha256 && (
                      <span className="block break-all font-mono text-xs text-content-muted">
                        {values("shaListed", { hash: said.evidence_sha256 })}
                      </span>
                    )}
                  </span>
                  <span className="flex shrink-0 items-center gap-2">
                    <Tag of={record} />
                    <span className="tabular-nums">
                      {money(record.native_amount!, record.source_currency!)}
                    </span>
                    {record.valuation_id && (
                      <button
                        type="button"
                        disabled={remove.isPending}
                        aria-label={values("deleteOf", { name: of.name, day: dates.day(record.day) })}
                        className="text-status-error hover:underline"
                        onClick={() => confirmDelete(record.valuation_id!, record.day)}
                      >
                        {values("delete")}
                      </button>
                    )}
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </section>
      {adding === "value" && (
        <Sheet title={t("addValue")} onClose={() => setAdding(undefined)}>
          {save.error && <ErrorAlert message={save.error.message} />}
          <ValueForm
            kind={valueKind(of)}
            owed={of.owed}
            base={of.currency}
            of={{ name: of.name, currency: of.source_currency }}
            disabled={save.isPending}
            onSave={(value) => save.mutate(value, { onSuccess: () => setAdding(undefined) })}
          />
        </Sheet>
      )}
      {(adding === "out" || adding === "back") && (
        <Sheet title={t(`move.${verb}.${adding}`)} onClose={() => setAdding(undefined)}>
          <MoveForm
            of={of}
            back={adding === "back"}
            onDone={(left) => {
              setAdding(undefined);
              setWaits(left);
            }}
          />
        </Sheet>
      )}
    </>
  );
}

/** A security: what is held of it in each account, its purchases, sales and listings, and every price of it. A typed
 * trade is changed where it stands, and a price that is typed here counts from its day. */
function Security({ of, reading }: { of: Asset; reading: boolean }) {
  const t = useTranslations("pages.assets");
  const portfolio = useTranslations("wealth.portfolio");
  const dates = useDates();
  const names = useNames();
  const trades = useTrades(today());
  const accounts = useAccounts();
  const files = useFiles();
  const price = useSavePrice();
  const trade = useSaveTrade();
  const remove = useDeleteTrade();
  const router = useRouter();
  const [tab, setTab] = useState<"records" | "prices">("records");
  // The trade that the sheet is of: a new one, or that of an id.
  const [trading, setTrading] = useState<string | "new">();
  const symbol = of.symbol!;
  const named = new Map(files.data?.map((file) => [file.id, file.name]));
  const error = trades.error ?? accounts.error ?? files.error ?? price.error ?? remove.error;
  const changed = trades.data?.items.find((item) => item.id === trading);

  function close() {
    setTrading(undefined);
    trade.reset();
  }

  function row(record: AssetRecord) {
    const text = record.side
      ? t(record.side === "BUY" ? "bought" : "sold", {
          units: plain(record.units!),
          price: `${record.source_currency} ${plain(record.price!)}`,
        })
      : t("listed", { units: record.units ? plain(record.units) : "—" });
    return (
      <>
        <span className="min-w-0 break-words text-left">
          {text}
          <span className="block text-xs text-content-muted">
            {[dates.day(record.day), record.file_id && named.get(record.file_id)].filter(Boolean).join(" · ")}
          </span>
        </span>
        <span className="flex shrink-0 items-center gap-2">
          <Tag of={record} />
          <span className="tabular-nums">
            {record.native_amount && record.source_currency ? money(record.native_amount, record.source_currency) : ""}
          </span>
        </span>
      </>
    );
  }

  const line = "flex w-full items-start justify-between gap-3 px-4 py-2 text-sm";
  return (
    <>
      {error && <ErrorAlert message={error.message} />}
      {of.accounts.length > 0 && (
        <ul aria-label={t("accounts")} className="card divide-y">
          {of.accounts.map((held) => (
            <li key={held.account_id} className="flex justify-between gap-3 px-4 py-2 text-sm">
              <span className="min-w-0 break-words">{names.account(held.name)}</span>
              <span className="shrink-0 tabular-nums">
                {held.units ? t("units", { units: plain(held.units) }) : "—"}
              </span>
            </li>
          ))}
        </ul>
      )}
      <History of={of} />
      <div role="group" aria-label={t("shown")} className="seg grid grid-cols-2">
        {(["records", "prices"] as const).map((each) => (
          <button key={each} type="button" aria-pressed={tab === each} onClick={() => setTab(each)}>
            {t(each)}
          </button>
        ))}
      </div>
      {tab === "records" ? (
        <>
          <button type="button" className="btn-secondary w-full py-1.5 text-sm" onClick={() => setTrading("new")}>
            ＋ {t("recordTrade")}
          </button>
          <section aria-label={t("records")} className="card">
            {of.records.length === 0 ? (
              <p className="px-4 py-3 text-sm text-content-muted">{t("noRecords")}</p>
            ) : (
              <ul className="divide-y">
                {of.records.map((record, index) => (
                  <li key={index}>
                    {record.trade_id ? (
                      <button
                        type="button"
                        // The form of a trade starts from what is listed: not from what was there before a save.
                        disabled={reading || trades.isFetching}
                        className={line}
                        onClick={() => setTrading(record.trade_id!)}
                      >
                        {row(record)}
                      </button>
                    ) : (
                      <Link href={`/files/${record.file_id}`} className={line}>
                        {row(record)}
                      </Link>
                    )}
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      ) : (
        <section aria-label={t("prices")}>
          <Closes
            label={t("addPrice")}
            rows={of.prices.map((each) => ({
              day: each.day,
              value: each.price,
              currency: each.currency,
              source: t(`source.${each.source}`),
            }))}
            add={t("addPrice")}
            valueLabel={t("priceValue")}
            currency={of.source_currency}
            disabled={price.isPending}
            reading={reading}
            onSave={(said, saved) =>
              price.mutate({ symbol, day: said.day, currency: said.currency, price: said.value }, { onSuccess: saved })
            }
          />
        </section>
      )}
      {trading && trades.data && (trading === "new" || changed) && (
        <Sheet title={t(changed ? "changeTrade" : "recordTrade")} onClose={close}>
          {trade.error && <ErrorAlert message={trade.error.message} />}
          {changed?.payment && (
            <p className="text-sm">
              <Link href={`/transactions/${changed.payment.entry_id}`} className="text-accent hover:underline">
                {t("payment", { memo: changed.payment.memo })}
              </Link>
            </p>
          )}
          <TradeForm
            key={trading}
            held={trades.data.accounts}
            accounts={accounts.data ?? []}
            of={
              changed
                ? { ...changed, price: changed.price_stated ? plain(changed.price) : null, units: plain(changed.units) }
                : { symbol, currency: of.source_currency }
            }
            disabled={trade.isPending}
            onSave={(said) => trade.mutate({ ...said, id: changed?.id }, { onSuccess: close })}
          />
          {changed && (
            <button
              type="button"
              disabled={remove.isPending}
              className="btn-danger mt-2 w-full"
              onClick={() => {
                const said = portfolio("confirmTradeDelete", { symbol, day: dates.day(changed.day) });
                if (!window.confirm(said)) return;
                const last = of.records.length === 1;
                remove.mutate(changed.id, { onSuccess: () => (last ? router.push("/assets") : close()) });
              }}
            >
              {t("deleteTrade")}
            </button>
          )}
        </Sheet>
      )}
    </>
  );
}

export function AssetView({ asked }: { asked: AssetAsked }) {
  const t = useTranslations("pages.assets");
  const asset = useAsset(asked);
  const of = asset.data;
  if (!of) return asset.error ? <ErrorAlert message={asset.error.message} /> : <Loading label={t("loading")} />;
  return (
    <>
      <PageHeader title={of.name} />
      {asset.error && <ErrorAlert message={asset.error.message} />}
      <Worth of={of} />
      {of.symbol ? <Security of={of} reading={asset.isFetching} /> : <Thing of={of} />}
    </>
  );
}
