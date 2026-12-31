// More money lent or deposited, or some of it back. Going out it is added to the thing, paid from an account or had
// already. Coming back it is a record of money between two accounts, as any other: the server says what that will do.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Chips } from "@/components/Chips";
import { Preview } from "@/components/record/RecordForm";
import { ErrorAlert, Loading } from "@/components/ui";
import { grouped, ungrouped } from "@/lib/amount";
import { type Asset, type NewAsset, useAddAsset, useFileTargets, useTypeEntry } from "@/lib/api/queries";
import { today } from "@/lib/period";
import { useNames } from "@/lib/names";

export function MoveForm({ of, back, onDone }: { of: Asset; back: boolean; onDone: (waits: boolean) => void }) {
  const t = useTranslations("pages.assets.move");
  const names = useNames();
  const accounts = useFileTargets();
  const add = useAddAsset();
  const enter = useTypeEntry();
  const [amount, setAmount] = useState("");
  const [day, setDay] = useState(today);
  const [other, setOther] = useState("");
  const kind = of.kind as NewAsset["kind"];

  if (!accounts.data) return accounts.error ? <ErrorAlert message={accounts.error.message} /> : <Loading label={t("loading")} />;
  const paying = accounts.data.filter(
    (one) => (one.nature === null || one.nature === "bank" || one.nature === "card") && one.currency === of.source_currency,
  );
  const value = ungrouped(amount);
  const lines = [
    { account_id: other, direction: "debit" as const, amount: value },
    { account_id: of.account_id!, direction: "credit" as const, amount: value },
  ];
  const verb = `${kind === "money_lent" ? "lent" : "deposit"}.${back ? "back" : "out"}` as const;

  function save(event: React.FormEvent) {
    event.preventDefault();
    if (back) {
      const entry = { day, memo: `${t(verb)} ${of.name}`, lines, draft: false, month_only: false, counterparty: of.name };
      enter.mutate(entry, { onSuccess: () => onDone(false) });
      return;
    }
    const asset = { kind, name: of.name, currency: of.source_currency, quantity: value, price: null, day };
    add.mutate({ ...asset, paid_from: other || null, let: false }, { onSuccess: (made) => onDone(made.waits) });
  }

  const error = add.error ?? enter.error;
  return (
    <form aria-label={t(verb)} onSubmit={save} className="space-y-3 text-sm">
      <fieldset disabled={add.isPending || enter.isPending} className="space-y-3">
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("amount", { currency: of.source_currency })}</span>
          <input
            required
            inputMode="decimal"
            pattern={grouped(4)}
            className="input"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("day")}</span>
          <input type="date" required className="input" value={day} onChange={(e) => setDay(e.target.value)} />
        </label>
        <Chips
          label={t(back ? "into" : "from")}
          options={[...(back ? [] : [["", t("noPayment")] as const]), ...paying.map((one) => [one.id, names.account(one.name)] as const)]}
          value={other}
          onChange={setOther}
        />
        {back && paying.length === 0 && <p className="text-content-muted">{t("noAccount", { currency: of.source_currency })}</p>}
        {back && other && Number(value) > 0 && <Preview tried={{ day, month_only: false, lines }} />}
        {error && <ErrorAlert message={error.message} />}
        <button type="submit" disabled={back && !other} className="btn-primary w-full">
          {t(verb)}
        </button>
      </fieldset>
    </form>
  );
}
