// The dividends of the books. A statement lists what arrived; what was withheld before is typed here, and which
// security paid where the statement does not say.

import { useTranslations } from "next-intl";

import { grouped, ungrouped } from "@/lib/amount";
import type { Account, Dividend, RecordedDividend, Withheld } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";

import { DividendForm } from "./DividendForm";

interface Props {
  items: Dividend[];
  securities: string[]; // that are held or were traded
  accounts: Account[];
  disabled: boolean;
  onRecord: (dividend: RecordedDividend, saved: () => void) => void;
  onSave: (withheld: Withheld) => void;
  // `of`: how the dividend is named. `recorded`: the person recorded the payment, so its money goes too.
  onDelete: (id: string, of: string, recorded: boolean) => void;
}

export function Dividends({ items, securities, accounts, disabled, onRecord, onSave, onDelete }: Props) {
  const t = useTranslations("wealth.dividends");
  const dates = useDates();
  return (
    <section aria-label={t("title")} className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("title")}</h2>
      {items.length === 0 && <p className="px-4 py-2 text-sm text-content-muted">{t("empty")}</p>}
      <ul className="divide-y">
        {items.map((of) => {
          const name = of.security || of.memo || t("unnamed");
          const untaxed = Number(of.tax) === 0;
          const named = t("named", { name, day: dates.day(of.day) });
          return (
            <li key={of.id ?? `${of.day} ${of.memo} ${of.net}`} className="space-y-2 px-4 py-3 text-sm">
              <p className="flex items-start justify-between gap-3">
                <span className="min-w-0 break-words">
                  <span className="font-medium">{of.memo ?? name}</span>
                  <span className="block text-xs text-content-muted">
                    {dates.day(of.day)}
                    {of.security ? ` · ${t("ofSecurity", { security: of.security })}` : ""}
                    {of.memo === null ? ` · ${t("noPayment")}` : ""}
                  </span>
                </span>
                <span className="shrink-0 tabular-nums">{t("arrived", { amount: money(of.net, of.currency) })}</span>
              </p>
              {of.id && (
                <p className="flex flex-wrap items-center justify-between gap-2">
                  <span className="text-content-muted">
                    {untaxed
                      ? t("untaxed")
                      : t("gross", { gross: money(of.gross, of.currency), tax: money(of.tax, of.currency) })}
                  </span>
                  <button
                    type="button"
                    disabled={disabled}
                    onClick={() => onDelete(of.id!, named, of.recorded)}
                    aria-label={t(of.recorded ? "deleteOf" : "removeOf", { of: named })}
                    className="text-status-error hover:underline"
                  >
                    {of.recorded ? t("delete") : t("remove")}
                  </button>
                </p>
              )}
              {(untaxed || !of.security) && (
                <form
                  className="flex flex-wrap items-center gap-2"
                  onSubmit={(event) => {
                    event.preventDefault();
                    const said = new FormData(event.currentTarget);
                    const tax = ungrouped(String(said.get("tax") ?? "")) || null;
                    const security = of.security || String(said.get("security") ?? "");
                    if (tax || security !== of.security)
                      onSave({ day: of.day, currency: of.currency, net: of.net, tax, security });
                  }}
                >
                  {!of.security && securities.length > 0 && (
                    <select
                      name="security"
                      required={!untaxed}
                      aria-label={t("security", { of: named })}
                      className="input w-44 py-1 text-sm"
                    >
                      <option value="">{t("which")}</option>
                      {securities.map((security) => (
                        <option key={security} value={security}>
                          {security}
                        </option>
                      ))}
                    </select>
                  )}
                  {untaxed && (
                    <input
                      name="tax"
                      inputMode="decimal"
                      pattern={grouped(4)}
                      aria-label={t("tax", { of: named })}
                      placeholder={t("taxHint", { currency: of.currency })}
                      className="input w-44 py-1 text-sm"
                    />
                  )}
                  <button type="submit" disabled={disabled} className="btn-secondary py-1 text-sm">
                    {!untaxed ? t("saveSecurity") : of.security ? t("saveTax") : t("saveBoth")}
                  </button>
                </form>
              )}
            </li>
          );
        })}
      </ul>
      <DividendForm securities={securities} accounts={accounts} disabled={disabled} onRecord={onRecord} />
    </section>
  );
}
