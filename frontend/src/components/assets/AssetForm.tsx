// Add anything that a person has: what it is, how much of it, and which money paid for it, or that they had it already.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { grouped, ungrouped } from "@/lib/amount";
import type { Account, NewAsset } from "@/lib/api/queries";

const KINDS = ["stock", "fund", "property", "car", "gold", "wealth_product", "money_lent", "other"] as const;

interface Props {
  /** The currency of the reports: what a thing is in unless another one is typed. */
  base: string;
  /** The accounts of the person: those that hold money of the currency can have paid. */
  accounts: Account[];
  disabled: boolean;
  onSave: (asset: NewAsset, saved: () => void) => void;
}

export function AssetForm({ base, accounts, disabled, onSave }: Props) {
  const t = useTranslations("wealth.asset");
  const [kind, setKind] = useState<NewAsset["kind"]>("stock");
  const [currency, setCurrency] = useState(base);
  const paying = accounts.filter(
    (of) => (of.nature === null || of.nature === "bank" || of.nature === "card") && of.currency === currency,
  );
  // Only a stock or a fund has a price of the market, which stands in where none is typed.
  const market = kind === "stock" || kind === "fund";
  return (
    <form
      aria-label={t("add")}
      className="grid grid-cols-2 gap-2 text-sm"
      onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const said = Object.fromEntries(new FormData(form)) as Record<string, string>;
        const asset = {
          kind,
          name: said.name,
          currency,
          quantity: ungrouped(said.quantity),
          price: ungrouped(said.price) || null,
          day: said.day,
          paid_from: said.paid_from || null,
          let: false,
        };
        onSave(asset, () => {
          form.reset();
          setKind("stock");
          setCurrency(base);
        });
      }}
    >
      {/* Locked while it is saved: the reset that follows must not clear what is typed meanwhile. */}
      <fieldset disabled={disabled} className="contents">
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("kind")}</span>
          <select value={kind} onChange={(event) => setKind(event.target.value as NewAsset["kind"])} className="input">
            {KINDS.map((of) => (
              <option key={of} value={of}>
                {t(`kinds.${of}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{market ? t("symbol") : t("name")}</span>
          <input name="name" required maxLength={200} className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("quantity")}</span>
          <input name="quantity" required defaultValue="1" inputMode="decimal" pattern={grouped(6)} className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("price")}</span>
          <input
            name="price"
            required={!market}
            inputMode="decimal"
            pattern={grouped(8)}
            placeholder={market ? t("dayPrice") : ""}
            className="input"
          />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("currency")}</span>
          <input
            required
            maxLength={3}
            value={currency}
            onChange={(event) => setCurrency(event.target.value.toUpperCase())}
            className="input uppercase"
          />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("day")}</span>
          <input type="date" name="day" required className="input" />
        </label>
        <label className="col-span-2 grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("paidFrom")}</span>
          <select name="paid_from" className="input">
            <option value="">{t("noPayment")}</option>
            {paying.map((of) => (
              <option key={of.id} value={of.id}>
                {of.name}
              </option>
            ))}
          </select>
        </label>
        <button type="submit" className="btn-primary col-span-full">
          {t("save")}
        </button>
      </fieldset>
    </form>
  );
}
