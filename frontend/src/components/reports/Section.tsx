import { useTranslations } from "next-intl";

import { money } from "@/lib/format";
import { useNames } from "@/lib/names";
import { useSaid } from "@/lib/said";

export interface Row {
  key: string;
  label: string;
  amount: string;
  /** What the amount is in its own currency, when that is not the base currency. */
  native?: { amount: string; currency: string };
  /** There is no rate for that currency, so the line is in no total. */
  unrated?: boolean;
  /** No file says what it is worth, so there is no amount. */
  unvalued?: boolean;
  /** Nothing ever stated what the account holds, so its amount says nothing. */
  unknown?: boolean;
  toConfirm?: boolean;
  /** It is the person's and cannot be had yet. */
  restricted?: boolean;
  /** What a reader should know of the amount. */
  note?: string;
  /** Set on a line of the books: the row opens what it is made of. */
  onOpen?: () => void;
  /** How many accounts its account is part of. */
  depth?: number;
}

interface Props {
  title: string;
  currency: string;
  rows: Row[];
  total?: { label: string; amount: string };
}

/** One part of a report: its lines and what the server says they add up to. */
export function Section({ title, currency, rows, total }: Props) {
  const t = useTranslations("statements");
  return (
    <section aria-label={title} className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">{title}</h2>
      {rows.length === 0 && <p className="px-4 py-2 text-sm text-content-muted">{t("section.nothing")}</p>}
      <ul>
        {rows.map((row) => {
          const content = (
            <>
              <span className="min-w-0 break-words" style={{ paddingLeft: `${(row.depth ?? 0) * 1.25}rem` }}>
                {row.label}
                {row.toConfirm && <span className="badge-warning ml-2">{t("toConfirm")}</span>}
                {row.restricted && <span className="badge-muted ml-2">{t("section.restricted")}</span>}
                {row.note && <span className="block text-xs text-content-muted">{row.note}</span>}
              </span>
              <span className="shrink-0 text-right tabular-nums">
                {row.unrated || row.unvalued || row.unknown ? "" : money(row.amount, currency)}
                {row.native && (
                  <span className="block text-xs text-content-muted">{money(row.native.amount, row.native.currency)}</span>
                )}
                {row.unrated && <span className="block text-xs text-status-warning">{t("section.noRate")}</span>}
                {row.unknown && <span className="block text-xs text-status-warning">{t("section.balanceUnknown")}</span>}
                {row.unvalued && <span className="block text-xs text-status-warning">{t("section.noValue")}</span>}
              </span>
            </>
          );
          const layout = "flex w-full items-start justify-between gap-3 px-4 py-2 text-left text-sm";
          return (
            <li key={row.key}>
              {row.onOpen ? (
                <button type="button" onClick={row.onOpen} className={`${layout} hover:bg-surface-muted`}>
                  {content}
                </button>
              ) : (
                <div className={layout}>{content}</div>
              )}
            </li>
          );
        })}
      </ul>
      {total && (
        <p className="flex justify-between gap-3 border-t px-4 py-2 text-sm font-semibold">
          <span>{total.label}</span>
          <span className="tabular-nums">{money(total.amount, currency)}</span>
        </p>
      )}
    </section>
  );
}

interface AccountLine {
  account_id: string;
  name: string;
  amount: string;
  source_currency: string;
  native_amount: string;
  confirmed: boolean;
  liquidity?: string | null;
  unexplained?: string;
  balance_unknown?: boolean;
}

/** A line of the balance sheet or of the income statement, as a row. */
export function useAccountRow(base: string, warnings: Record<string, string>[]) {
  const t = useTranslations("statements.section");
  const { account } = useNames();
  return (line: AccountLine): Row => {
    const foreign = line.source_currency !== base;
    return {
      key: `${line.account_id} ${line.name} ${line.source_currency}`,
      label: account(line.name),
      amount: line.amount,
      native: foreign ? { amount: line.native_amount, currency: line.source_currency } : undefined,
      unrated: warnings.some((of) => of.type === "missing_fx_rate" && of.base_currency === line.source_currency),
      toConfirm: !line.confirmed,
      unknown: line.balance_unknown,
      restricted: line.liquidity === "restricted",
      note: Number(line.unexplained ?? 0)
        ? t("unexplained", { amount: money(line.unexplained as string, base) })
        : undefined,
    };
  };
}

export function Warnings({ messages }: { messages: string[] }) {
  const said = useSaid();
  if (messages.length === 0) return null;
  return (
    <div role="alert" className="alert-warning space-y-1">
      {messages.map((message) => (
        <p key={message}>{said(message)}</p>
      ))}
    </div>
  );
}
