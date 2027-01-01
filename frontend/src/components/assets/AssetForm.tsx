// Add anything that a person has or owes beside the money of their statements: its kind is chosen first, and each kind
// asks only what it needs. What a list of kinds below says is worth an amount alone is typed as a value.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { Chips } from "@/components/Chips";
import { ErrorAlert } from "@/components/ui";
import { ValueForm } from "@/components/values/ValueForm";
import { MONEY_KINDS } from "@/components/assets/asset";
import { grouped, ungrouped } from "@/lib/amount";
import { type Account, type NewAsset, useForeseenPayment, type Valuation, type Valuations } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money as inMoney } from "@/lib/format";
import { useNames } from "@/lib/names";
import { useStill } from "@/lib/still";
import { today } from "@/lib/period";

const KINDS = ["stock", "fund", "property", "car", "gold", "wealth_product", "money_lent", "other"] as const;
// The typed values of these kinds are of things that are added above and then valued on their own page.
const ADDED_FIRST = ["property_value", "let_property_value", "other_asset"];

type Kind = NewAsset["kind"] | Valuation["kind"];

const decimal = (places: number) => new RegExp(`^(${grouped(places)})$`);

/** What is said under the chosen account: what the books would do with the payment, asked of them once all is typed. */
function Payment({ asset, account }: { asset: NewAsset | undefined; account: Account }) {
  const t = useTranslations("wealth.asset");
  const dates = useDates();
  const names = useNames();
  const { data, error } = useForeseenPayment(useStill(asset));
  if (asset && error) return <ErrorAlert message={error.message} />;
  const said = t(asset?.kind === "stock" || asset?.kind === "fund" ? "paidTrade" : "paid", { account: names.account(account.name) });
  if (!asset || !data || data.outcome === "no_payment") return said;
  const line = data.line && {
    day: dates.day(data.line.day),
    memo: data.line.memo,
    amount: inMoney(data.line.amount, data.line.currency),
  };
  if (data.outcome === "waits") return `${t("foreseen.uncovered")} ${said}`;
  if (data.outcome === "not_listed") return t("foreseen.notListed");
  return t(`foreseen.${data.outcome}`, line!);
}

interface Props {
  /** The currency of the reports: what a thing is in unless another one is chosen. */
  base: string;
  /** The accounts of the person: those that hold money of the currency can have paid. */
  accounts: Account[];
  /** What a typed value can be of. */
  typed: Valuations["kinds"];
  disabled: boolean;
  onSave: (asset: NewAsset, saved: () => void) => void;
  onValue: (value: Omit<Valuation, "id">, saved: () => void) => void;
}

export function AssetForm({ base, accounts, typed, disabled, onSave, onValue }: Props) {
  const t = useTranslations("wealth.asset");
  const names = useNames();
  const [kind, setKind] = useState<Kind>("stock");
  const [more, setMore] = useState(false);
  const [name, setName] = useState("");
  const [currency, setCurrency] = useState(base);
  const [another, setAnother] = useState(false);
  const [use, setUse] = useState<"own" | "let">("own");
  const [from, setFrom] = useState("");
  // What the fields of the form hold beside the name, for the question of what the payment would do.
  const [fields, setFields] = useState<Record<string, string>>({});

  const added = (KINDS as readonly string[]).includes(kind) ? (kind as NewAsset["kind"]) : null;
  const others = typed.filter((of) => !ADDED_FIRST.includes(of.kind));
  // Only a stock or a fund has a price of the market, which stands in where none is typed.
  const market = kind === "stock" || kind === "fund";
  const money = MONEY_KINDS.includes(kind);
  // A home, a car or another thing is one thing: what it is worth is asked, and how many only under the details.
  const one = added === "property" || added === "car" || added === "other";
  const currencies = [...new Set([base, ...accounts.map((of) => of.currency)])];
  const paying = accounts.filter(
    (of) => (of.nature === null || of.nature === "bank" || of.nature === "card") && of.currency === currency,
  );
  // An account of a file of this name is counted already: a deposit that a statement lists is one.
  const said = name.trim().toLowerCase();
  const filed = money && said ? accounts.find((of) => of.file_ids.length > 0 && of.name.toLowerCase().includes(said)) : undefined;
  const paidBy = paying.find((of) => of.id === from);

  function choose(of: Kind) {
    setKind(of);
    setFrom("");
    setFields({});
  }

  /** The asset as it would be saved, from what the fields hold. */
  function asSaved(said: Record<string, string>): NewAsset {
    return {
      kind: added!,
      name,
      currency,
      quantity: ungrouped(money ? (said.amount ?? "") : (said.quantity ?? "1")),
      price: money ? null : ungrouped(said.price ?? "") || null,
      day: said.day ?? "",
      paid_from: paidBy?.id ?? null,
      let: added === "property" && use === "let",
    };
  }

  const tried = added && paidBy ? asSaved(fields) : undefined;
  const complete =
    tried &&
    name.trim() &&
    tried.day &&
    decimal(6).test(tried.quantity as string) &&
    (money || (tried.price ? decimal(8).test(tried.price as string) : market));

  return (
    <div className="space-y-3 text-sm">
      <div className="space-y-2">
        <Chips
          label={t("kind")}
          options={[...KINDS.map((of) => [of, t(`kinds.${of}`)] as const)]}
          value={kind as (typeof KINDS)[number]}
          onChange={choose}
        />
        {more ? (
          <Chips
            label={t("others")}
            options={others.map((of) => [of.kind, names.kind(of.kind)] as const)}
            value={kind as Valuation["kind"]}
            onChange={choose}
          />
        ) : (
          <button type="button" className="text-accent hover:underline" onClick={() => setMore(true)}>
            ＋ {t("others")}
          </button>
        )}
      </div>
      {!added ? (
        <ValueForm
          key={kind}
          kind={kind as Valuation["kind"]}
          owed={others.find((of) => of.kind === kind)?.liquidity === "liability"}
          base={base}
          disabled={disabled}
          onSave={onValue}
        />
      ) : (
        <form
          aria-label={t("add")}
          className="grid grid-cols-2 gap-3"
          onChange={(event) => setFields(Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>)}
          onSubmit={(event) => {
            event.preventDefault();
            const asset = asSaved(Object.fromEntries(new FormData(event.currentTarget)) as Record<string, string>);
            const form = event.currentTarget;
            onSave(asset, () => {
              form.reset();
              setKind("stock");
              setName("");
              setCurrency(base);
              setAnother(false);
              setUse("own");
              setFrom("");
              setFields({});
            });
          }}
        >
          {/* Locked while it is saved: the reset that follows must not clear what is typed meanwhile. */}
          <fieldset disabled={disabled} className="contents">
            <label className="col-span-2 grid grid-cols-1 gap-1">
              <span className="text-xs text-content-muted">{market ? t("symbol") : t("name")}</span>
              <input required maxLength={200} className="input" value={name} onChange={(e) => setName(e.target.value)} />
            </label>
            {filed && <p className="col-span-2 text-xs text-content-muted">{t("filed", { name: filed.name })}</p>}
            {money ? (
              <label className="col-span-2 grid grid-cols-1 gap-1">
                <span className="text-xs text-content-muted">{t("amount")}</span>
                <input key="amount" name="amount" required inputMode="decimal" pattern={grouped(4)} className="input" />
              </label>
            ) : (
              <>
                {!one && (
                  <label className="grid grid-cols-1 gap-1">
                    <span className="text-xs text-content-muted">{t("quantity")}</span>
                    <input key="quantity" name="quantity" required defaultValue="1" inputMode="decimal" pattern={grouped(6)} className="input" />
                  </label>
                )}
                <label className={`grid grid-cols-1 gap-1 ${one ? "col-span-2" : ""}`}>
                  <span className="text-xs text-content-muted">
                    {one && (fields.quantity ?? "1") === "1" ? t("value") : t("price")}
                  </span>
                  <input
                    key="price"
                    name="price"
                    required={!market}
                    inputMode="decimal"
                    pattern={grouped(8)}
                    placeholder={market ? t("dayPrice") : ""}
                    className="input"
                  />
                </label>
              </>
            )}
            <label className="col-span-2 grid grid-cols-1 gap-1">
              <span className="text-xs text-content-muted">{t(money ? (added === "money_lent" ? "lentOn" : "depositedOn") : "day")}</span>
              <input type="date" name="day" required defaultValue={today()} className="input" />
            </label>
            <details className="col-span-2">
              <summary className="flex min-h-11 cursor-pointer items-center text-accent">{t("more")}</summary>
              <div className="grid grid-cols-2 gap-3">
                <div className="col-span-2 space-y-2">
                  <Chips
                    label={t("currency")}
                    options={[...currencies.map((of) => [of, of] as const), ["", t("anotherCurrency")] as const]}
                    value={another ? "" : currency}
                    onChange={(of) => {
                      setAnother(of === "");
                      setCurrency(of);
                      setFrom("");
                    }}
                  />
                  {another && (
                    <input
                      required
                      maxLength={3}
                      aria-label={t("currencyCode")}
                      placeholder={t("currencyCode")}
                      value={currency}
                      onChange={(e) => setCurrency(e.target.value.toUpperCase())}
                      className="input w-32 uppercase"
                    />
                  )}
                </div>
                {one && (
                  <label className="grid grid-cols-1 gap-1">
                    <span className="text-xs text-content-muted">{t("quantity")}</span>
                    <input key="quantity" name="quantity" required defaultValue="1" inputMode="decimal" pattern={grouped(6)} className="input" />
                  </label>
                )}
                {added === "property" && (
                  <div className="col-span-2 space-y-1">
                    <Chips
                      label={t("use")}
                      options={[
                        ["own", t("own")],
                        ["let", t("let")],
                      ]}
                      value={use}
                      onChange={setUse}
                    />
                    <p className="text-xs text-content-muted">{t(use === "let" ? "letAbout" : "ownAbout")}</p>
                  </div>
                )}
                <div className="col-span-2 space-y-1">
                  <Chips
                    label={t(added === "money_lent" ? "lentFrom" : "paidFrom")}
                    options={[["", t("noPayment")] as const, ...paying.map((of) => [of.id, names.account(of.name)] as const)]}
                    value={paidBy?.id ?? ""}
                    onChange={setFrom}
                  />
                  <div className="rounded-md bg-surface-muted p-2 text-xs text-content-muted">
                    {paidBy ? <Payment asset={complete ? tried : undefined} account={paidBy} /> : t("had")}
                  </div>
                </div>
              </div>
            </details>
            <button type="submit" className="btn-primary col-span-full">
              {t("save")}
            </button>
          </fieldset>
        </form>
      )}
    </div>
  );
}
