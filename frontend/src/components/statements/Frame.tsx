// What the statement pages and Home share: the period in the address, the bell of the to-do list, and the names of
// lines in Chinese.

import { Bell } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";

import { CurrencyChoice } from "@/components/reports/CurrencyChoice";
import { PeriodStepper } from "@/components/reports/PeriodStepper";
import { useCoverage, useCurrencies, useSettings, useToConfirm } from "@/lib/api/queries";
import { today } from "@/lib/period";
import { readSpan, type Span } from "@/lib/span";
import { todoCount } from "@/lib/todo";
import { categoryName, chineseMonth } from "@/lib/words";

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
  const span = readSpan(params, latest);
  const view: View = {
    currency: params.get("currency") ?? undefined,
    restricted: params.get("include_restricted") !== "false",
  };
  function show(to: Span, seen: View) {
    const query = new URLSearchParams({ start: to.start, end: to.end });
    if (seen.currency) query.set("currency", seen.currency);
    if (!seen.restricted) query.set("include_restricted", "false");
    router.replace(`${path}?${query}`, { scroll: false });
  }
  return {
    span,
    view,
    go: (to: Span) => show(to, view),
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
  return (
    <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-sm">
      {base && currencies && (
        <CurrencyChoice
          base={base}
          chosen={view.currency}
          currencies={currencies}
          label="按什么币种看"
          onChoose={(currency) => see({ currency })}
        />
      )}
      {restricted && (
        <label className="flex items-center gap-2">
          <input type="checkbox" checked={view.restricted} onChange={(event) => see({ restricted: event.target.checked })} />
          包含受限和变现难的资产
        </label>
      )}
    </div>
  );
}

export function PeriodHeader({ span, go, held }: Pick<ReturnType<typeof useSpan>, "span" | "go" | "held">) {
  const points = useToConfirm().data;
  const count = todoCount(points, held);
  return (
    <div className="flex items-center justify-between gap-2">
      <PeriodStepper span={span} onChange={go} held={held} />
      <Link href="/todo" aria-label={`待办 ${count} 件`} className="relative shrink-0 rounded-md p-2 hover:bg-surface-muted">
        <Bell className="h-5 w-5" aria-hidden="true" />
        {count > 0 && <span className="badge-warning absolute -right-1 -top-1 px-1 py-0">{count}</span>}
      </Link>
    </div>
  );
}

/** The address of another statement, of the same period. */
export const statement = (path: string, span: Span) => `${path}?start=${span.start}&end=${span.end}`;

const KINDS: Record<string, string> = {
  property_value: "房产",
  mortgage_balance: "房贷",
  cpf_balance: "公积金",
  retirement_account: "退休账户",
  social_security_personal_account: "社保个人账户",
  long_term_benefit_asset: "长期福利",
  long_term_savings: "长期储蓄",
  insurance_cash_value: "保单现金价值",
  esop: "员工持股",
  rsu: "限制性股票",
  stock_options: "期权",
  tax_refund: "待退税",
  tax_payable: "应缴税",
  other_asset: "其他资产",
  other_liability: "其他负债",
};

interface Named {
  name: string;
  nature?: string | null;
  holdings?: boolean;
  kind?: string | null;
  category?: string | null;
}

/** The name of a line: the accounts that the books make have English names, so they are named here. */
export function lineName(line: Named): string {
  if (line.nature === "in_transit") return "在途";
  if (line.nature === "outside") return "别处的自己账户";
  if (line.holdings) return `${line.name.replace(/ holdings$/, "")} 持仓`;
  if (line.kind) return `${line.name.replace(/ \([^)]*\)$/, "")}（${KINDS[line.kind] ?? line.kind}）`;
  if (line.name === "Income - To Confirm" || line.name === "Expense - To Confirm") return "待确认";
  if (line.name.endsWith("Exchange Differences")) return "汇兑差额";
  if (line.category && /^(Income|Expense) - /.test(line.name)) return categoryName(line.category);
  return line.name.replace(/^(Income|Expense) - /, "");
}

export const monthEnd = (day: string) => `${chineseMonth(day.slice(0, 7))}底`;
