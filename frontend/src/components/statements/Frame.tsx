// What the statement pages and Home share: the period in the address, the bell of the to-do list, and the names of
// the lines that the books make.

import { Bell } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";

import { CurrencyChoice } from "@/components/reports/CurrencyChoice";
import { PeriodStepper } from "@/components/reports/PeriodStepper";
import { useCoverage, useCurrencies, useSettings, useToConfirm } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { useNames } from "@/lib/names";
import { today } from "@/lib/period";
import { type Days, readSpan, useNamedSpan } from "@/lib/span";
import { todoCount } from "@/lib/todo";

/** How a statement is read: in which currency, and with or without what cannot be had. */
export interface View {
  currency?: string;
  restricted: boolean;
}

/** The period that a page shows: the one of its address, else the month of the latest file. */
export function useSpan(path: string) {
  const router = useRouter();
  const params = useSearchParams();
  const coverage = useCoverage();
  const held = coverage.data?.items;
  const latest = held?.map((of) => of.latest).sort().at(-1) ?? today();
  const span = useNamedSpan()(readSpan(params, latest));
  const view: View = {
    currency: params.get("currency") ?? undefined,
    restricted: params.get("include_restricted") !== "false",
  };
  function show(to: Days, seen: View) {
    const query = new URLSearchParams({ start: to.start, end: to.end });
    if (seen.currency) query.set("currency", seen.currency);
    if (!seen.restricted) query.set("include_restricted", "false");
    router.replace(`${path}?${query}`, { scroll: false });
  }
  return {
    span,
    view,
    go: (to: Days) => show(to, view),
    see: (changes: Partial<View>) => show(span, { ...view, ...changes }),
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

export function PeriodHeader({ span, go, held }: Pick<ReturnType<typeof useSpan>, "span" | "go" | "held">) {
  const points = useToConfirm().data;
  const count = todoCount(points, held);
  const t = useTranslations("statements");
  return (
    <div className="flex items-center justify-between gap-2">
      <PeriodStepper span={span} onChange={go} held={held} />
      <Link href="/todo" aria-label={t("todo", { count })} className="relative shrink-0 rounded-md p-2 hover:bg-surface-muted">
        <Bell className="h-5 w-5" aria-hidden="true" />
        {count > 0 && <span className="badge-warning absolute -right-1 -top-1 px-1 py-0">{count}</span>}
      </Link>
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
    if (node.kind === "side") return t(node.label === "income" ? "income" : "spending");
    if (node.kind === "upper") return t(`tree.${node.label}` as Parameters<typeof t>[0]);
    return node.kind === "category" ? category(node.label) : node.label;
  };
}

/** The name of a line: the accounts that the books make have English names, so they are named here. */
export function useLineName() {
  const t = useTranslations("statements");
  const { category, kind } = useNames();
  return (line: Named): string => {
    if (line.nature === "in_transit") return t("line.inTransit");
    if (line.nature === "outside") return t("line.elsewhere");
    if (line.holdings) return t("line.holdings", { name: line.name.replace(/ holdings$/, "") });
    if (line.kind) return t("line.typed", { name: line.name.replace(/ \([^)]*\)$/, ""), kind: kind(line.kind) });
    if (line.name === "Income - To Confirm" || line.name === "Expense - To Confirm") return t("toConfirm");
    if (line.name.endsWith("Exchange Differences")) return t("line.exchange");
    if (line.category && /^(Income|Expense) - /.test(line.name)) return category(line.category);
    return line.name.replace(/^(Income|Expense) - /, "");
  };
}

/** A day as the end of its month: `end of Mar 2026` or `2026年3月底`. */
export function useMonthEnd() {
  const t = useTranslations("statements");
  const { month } = useDates();
  return (day: string) => t("monthEnd", { month: month(day) });
}
