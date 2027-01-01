// A dividend that no file lists, or that a person has the advice of: its gross, the tax withheld, and where it went.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { grouped, ungrouped } from "@/lib/amount";
import type { Account, RecordedDividend } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

interface Props {
  securities: string[];
  accounts: Account[];
  disabled: boolean;
  onRecord: (dividend: RecordedDividend, saved: () => void) => void;
}

export function DividendForm({ securities, accounts, disabled, onRecord }: Props) {
  const t = useTranslations("wealth.dividendForm");
  const names = useNames();
  const [currency, setCurrency] = useState("");
  const received = accounts.filter(
    (of) => of.type === "asset" && of.nature === "bank" && of.currency === currency.toUpperCase() && of.active,
  );
  return (
    <form
      aria-label={t("title")}
      className="space-y-3 border-t px-4 py-3 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const said = new FormData(form);
        const text = (name: string) => String(said.get(name) ?? "").trim();
        onRecord(
          {
            security: text("security").toUpperCase(),
            day: text("day"),
            gross: ungrouped(text("gross")),
            tax: Number(ungrouped(text("tax"))) > 0 ? ungrouped(text("tax")) : null,
            currency: text("currency").toUpperCase(),
            account_id: text("account") || null,
          },
          () => {
            form.reset();
            setCurrency("");
          },
        );
      }}
    >
      <h3 className="font-semibold">{t("title")}</h3>
      <div className="grid gap-3 sm:grid-cols-3">
        <label className="grid gap-1">
          <span className="text-xs text-content-muted">{t("security")}</span>
          <input name="security" required maxLength={200} list="dividend-securities" className="input uppercase" />
          <datalist id="dividend-securities">
            {securities.map((of) => (
              <option key={of} value={of} />
            ))}
          </datalist>
        </label>
        <label className="grid gap-1">
          <span className="text-xs text-content-muted">{t("paidOn")}</span>
          <input type="date" name="day" required className="input" />
        </label>
        <label className="grid gap-1">
          <span className="text-xs text-content-muted">{t("currency")}</span>
          <input
            name="currency"
            required
            maxLength={3}
            value={currency}
            onChange={(event) => setCurrency(event.target.value)}
            className="input uppercase"
          />
        </label>
        <label className="grid gap-1">
          <span className="text-xs text-content-muted">{t("gross")}</span>
          <input name="gross" required inputMode="decimal" pattern={grouped(4)} className="input" />
        </label>
        <label className="grid gap-1">
          <span className="text-xs text-content-muted">{t("tax")}</span>
          <input name="tax" inputMode="decimal" pattern={grouped(4)} placeholder="0" className="input" />
        </label>
        <label className="grid gap-1">
          <span className="text-xs text-content-muted">{t("receivedOn")}</span>
          <select name="account" className="input">
            <option value="">{t("brokerageCash")}</option>
            {received.map((of) => (
              <option key={of.id} value={of.id}>
                {names.account(of.name)}
              </option>
            ))}
          </select>
        </label>
      </div>
      <p className="text-xs text-content-muted">{t("explain")}</p>
      <button type="submit" disabled={disabled} className="btn-primary py-1 text-sm">
        {t("record")}
      </button>
    </form>
  );
}
