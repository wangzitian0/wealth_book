// What the statement pages and Home share: the period in the address and the names of the lines that the books make.

import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { useEffect } from "react";

import { CurrencyChoice } from "@/components/reports/CurrencyChoice";
import { useCoverage, useCurrencies, useSettings } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { useNames } from "@/lib/names";
import { today } from "@/lib/period";
import { choose, type Days, readSpan, spanOf, useChosen, useNamedSpan } from "@/lib/span";

/** How a statement is read: in which currency, and with or without what cannot be had. */
export interface View {
  currency?: string;
  restricted: boolean;
}

/** The period that a page shows: the one of its address, else the month of `opened`, a day that the page is about,
 * else the one that was chosen last, else the month of the latest file, or of `otherwise` where no file is in. */
export function useSpan(path: string, { opened, otherwise }: { opened?: string; otherwise?: string } = {}) {
  const router = useRouter();
  const params = useSearchParams();
  const coverage = useCoverage();
  const chosen = useChosen();
  const held = coverage.data?.items;
  const latest = held?.map((of) => of.latest).sort().at(-1) ?? otherwise ?? today();
  const [start, end] = [params.get("start"), params.get("end")];
  const asked = start && end ? readSpan(params, latest) : undefined;
  const days =
    asked ?? (opened ? spanOf("m", opened) : readSpan(new URLSearchParams(chosen ?? ""), latest));
  const span = useNamedSpan()(days);
  useEffect(() => {
    if (start && end) choose({ by: null, start, end });
  }, [start, end]);
  const view: View = {
    currency: params.get("currency") ?? undefined,
    restricted: params.get("include_restricted") !== "false",
  };
  /** The address of this page with these changes; what else it says stays. */
  function show(changes: Record<string, string | undefined>) {
    const query = new URLSearchParams(params.toString());
    for (const [key, value] of Object.entries(changes)) {
      if (value === undefined) query.delete(key);
      else query.set(key, value);
    }
    router.replace(`${path}?${query}`, { scroll: false });
  }
  return {
    span,
    view,
    show,
    go: (to: Days) => {
      choose(to);
      // `month` is the audit's word for all of the time: a period ends it.
      show({ start: to.start, end: to.end, month: undefined });
    },
    see: (changes: Partial<View>) => {
      const next = { ...view, ...changes };
      show({
        start: span.start,
        end: span.end,
        currency: next.currency,
        include_restricted: next.restricted ? undefined : "false",
      });
    },
    held: held ?? [],
    ready: coverage.data !== undefined,
    error: coverage.error,
  };
}

/** The currency that a statement is read in, and, where it is asked, whether what cannot be had is in it. */
export function Views({ view, see, restricted }: { view: View; see: (changes: Partial<View>) => void; restricted?: boolean }) {
  const base = useSettings().data?.base_currency;
  const currencies = useCurrencies().data;
  const t = useTranslations("statements");
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
      {base && currencies && (
        <CurrencyChoice
          base={base}
          chosen={view.currency}
          currencies={currencies}
          onChoose={(currency) => see({ currency })}
        />
      )}
      {restricted && (
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={view.restricted} onChange={(event) => see({ restricted: event.target.checked })} />
          {t("restricted")}
        </label>
      )}
    </div>
  );
}

/** The address of another statement, of the same period. */
export const statement = (path: string, span: Days) => `${path}?start=${span.start}&end=${span.end}`;

interface Named {
  name: string;
  nature?: string | null;
  holdings?: boolean;
  kind?: string | null;
  category?: string | null;
}

/** The name of a node of the category tree: an upper one as the standard calls it, a category, or what the person
 * called their own. */
export function useNodeName() {
  const t = useTranslations("statements");
  const { category } = useNames();
  return (node: { kind: string; label: string }): string => {
    if (node.kind === "side") return t(node.label === "expense" ? "spending" : (node.label as "income" | "assets" | "liabilities"));
    if (node.kind === "upper") return t(`tree.${node.label}` as Parameters<typeof t>[0]);
    return node.kind === "category" ? category(node.label) : node.label;
  };
}

/** The name of a line: the accounts that the books make have English names, so they are named here. */
export function useLineName() {
  const t = useTranslations("statements");
  const { category, kind, account } = useNames();
  return (line: Named): string => {
    if (line.nature === "in_transit") return t("line.inTransit");
    if (line.nature === "outside") return t("line.elsewhere");
    if (line.holdings) return t("line.holdings", { name: account(line.name.replace(/ holdings$/, "")) });
    if (line.kind) return t("line.typed", { name: line.name.replace(/ \([^)]*\)$/, ""), kind: kind(line.kind) });
    if (line.name === "Income - To Confirm" || line.name === "Expense - To Confirm") return t("toConfirm");
    if (line.name.endsWith("Exchange Differences")) return t("line.exchange");
    if (line.category && /^(Income|Expense) - /.test(line.name)) return category(line.category);
    // A side that is no category, as `Expense - Card Bills`, is named whole, and a tree leaves its side out.
    const whole = account(line.name);
    return whole === line.name ? account(line.name.replace(/^(Income|Expense) - /, "")) : whole.replace(/^.+? · /, "");
  };
}

/** A day as the end of its month: `end of Mar 2026` or `2026年3月底`. */
export function useMonthEnd() {
  const t = useTranslations("statements");
  const { month } = useDates();
  return (day: string) => t("monthEnd", { month: month(day) });
}
