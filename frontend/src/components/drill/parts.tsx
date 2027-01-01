// What the pages under a report share: the head, the figure that the rows add up to, and a row that leads on.

import { ChevronRight, FileText } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { useAskAbout } from "@/lib/ask";
import { PageHeader } from "@/components/ui";
import { money } from "@/lib/format";
import { useDates } from "@/lib/dates";

import { useNextPath } from "../trail/column";

export function Head({ title, said }: { title?: string; said?: string }) {
  return <PageHeader title={title ?? "…"} description={said} />;
}

/** The figure of the page: what its rows add up to, and the way to ask about it. */
export function Total({ label, about, total, currency, count, start, end }: {
  label: string;
  /** What a question calls the figure, where the label says more. */
  about?: string;
  total: string;
  currency: string;
  count: number;
  start: string;
  end: string;
}) {
  const t = useTranslations("statements.drill");
  const figure = useTranslations("home.figure");
  const behind = useTranslations("statements.behind");
  const { day } = useDates();
  const ask = useAskAbout();
  return (
    <section aria-label={label} className="card px-3.5 py-3">
      <p className="text-xs text-content-muted">{label}</p>
      <p className="text-[28px] font-bold leading-tight tabular-nums">{money(total, currency)}</p>
      <p className="flex items-center justify-between gap-3 text-xs text-content-muted">
        {t("madeOf", { count })}
        <button
          type="button"
          className="text-accent"
          onClick={() => ask(figure("between", { name: about ?? label, amount: money(total, currency), start: day(start), end: day(end) }))}
        >
          {behind("ask")}
        </button>
      </p>
    </section>
  );
}

export function Row({ href, title, note, value, under, file }: {
  href?: string;
  title: React.ReactNode;
  note?: React.ReactNode;
  value?: React.ReactNode;
  under?: React.ReactNode;
  /** It leads to a file, not to a page. */
  file?: boolean;
}) {
  const next = useNextPath();
  const Icon = file ? FileText : ChevronRight;
  const inside = (
    <>
      <span className="min-w-0 grow break-words">
        <span className="font-medium">{title}</span>
        {note && <span className="block text-xs text-content-muted">{note}</span>}
      </span>
      <span className="shrink-0 text-right font-semibold tabular-nums">
        {value}
        {under && <span className="block text-xs font-normal text-content-muted">{under}</span>}
      </span>
      {href && <Icon aria-hidden="true" className="h-4 w-4 shrink-0 text-content-faint" />}
    </>
  );
  const box = "flex min-h-[52px] w-full items-center gap-3 px-3.5 py-2 text-left text-sm";
  if (!href) return <li className={box}>{inside}</li>;
  const chosen = next !== undefined && href.split("?")[0] === next;
  return (
    <li>
      <Link
        href={href}
        aria-current={chosen ? "true" : undefined}
        className={`${box} ${chosen ? "bg-accent-muted shadow-[inset_3px_0_0_var(--accent)]" : "hover:bg-surface-muted"}`}
      >
        {inside}
      </Link>
    </li>
  );
}
