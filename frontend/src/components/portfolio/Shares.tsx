// What the holdings are worth by their sector or by their country or region, as a ring and as a list.

import { useTranslations } from "next-intl";

import type { Holdings } from "@/lib/api/queries";
import { money } from "@/lib/format";

type Share = Holdings["by_sector"][number];

/** The colors in their fixed order. A part past them is gray, and the list names it all the same. */
const colorOf = (index: number) => (index < 8 ? `var(--series-${index + 1})` : "var(--foreground-muted)");

interface Props {
  title: string;
  unnamed: string; // what to call the holdings of which no list says it
  shares: Share[];
  currency: string;
}

export function Shares({ title, unnamed, shares, currency }: Props) {
  const t = useTranslations("wealth.shares");
  // The numbers only draw: what is written is the server's text. A ring of length 100 takes percents as they are.
  const lengths = shares.map((of) => Math.max(0, Number(of.percent ?? 0)));
  const starts = lengths.map((_, index) => lengths.slice(0, index).reduce((sum, length) => sum + length, 0));
  const gap = shares.length > 1 ? 0.8 : 0;
  return (
    <section aria-label={title} className="card">
      <h2 className="border-b px-4 py-2 text-sm font-semibold">{title}</h2>
      {shares.length === 0 ? (
        <p className="px-4 py-2 text-sm text-content-muted">{t("empty")}</p>
      ) : (
        <div className="space-y-3 px-4 py-3">
          <svg viewBox="0 0 42 42" className="mx-auto h-32 w-32 -rotate-90" aria-hidden="true">
            {shares.map((of, index) => (
              <circle
                key={of.name ?? ""}
                cx="21"
                cy="21"
                r="15.9"
                fill="none"
                strokeWidth="8"
                stroke={colorOf(index)}
                pathLength="100"
                strokeDasharray={`${Math.max(0, lengths[index] - gap)} 100`}
                strokeDashoffset={-starts[index]}
              >
                <title>{t("slice", { name: of.name ?? unnamed, percent: String(of.percent) })}</title>
              </circle>
            ))}
          </svg>
          <ul className="space-y-1.5 text-sm">
            {shares.map((of, index) => (
              <li key={of.name ?? ""} className="flex items-start justify-between gap-3">
                <span className="flex min-w-0 items-baseline gap-2">
                  <span className="h-2.5 w-2.5 shrink-0 rounded-full" style={{ background: colorOf(index) }} />
                  <span className="min-w-0 break-words">
                    {of.name ?? unnamed} <span className="text-xs text-content-muted">({of.count})</span>
                  </span>
                </span>
                <span className="shrink-0 text-right tabular-nums">
                  {of.percent !== null && <span className="font-medium">{of.percent}%</span>}
                  <span className="block text-xs text-content-muted">{money(of.amount, currency)}</span>
                </span>
              </li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
