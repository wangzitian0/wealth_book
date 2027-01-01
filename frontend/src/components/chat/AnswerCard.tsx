// The figures of an answer as cards: a number, a chart, one transaction, or what is missing. The server makes them from
// what it read of the books; the words here are of the page.

import Link from "next/link";
import { useTranslations } from "next-intl";

import type { Message } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useNames } from "@/lib/names";

type Card = Message["cards"][number];
type Of<K extends Card["kind"]> = Extract<Card, { kind: K }>;

/** The days that a figure is of: one day, a span, or none. */
function useDays() {
  const dates = useDates();
  return ({ start, end }: { start?: string | null; end?: string | null }) =>
    // A card stays in the chat, so a span says its years; one day is said once.
    !end ? "" : start ? dates.fullSpan(start, end) : dates.day(end);
}

function Metric({ of }: { of: Of<"metric"> }) {
  const t = useTranslations("wealth.chat.card");
  const days = useDays();
  const title = t(`figure.${of.figure}`);
  return (
    <section aria-label={title} className="card card-metric p-3">
      <p className="text-xs text-content-muted">{title}</p>
      <p className="text-[26px] font-bold leading-tight tabular-nums">{money(of.amount, of.currency)}</p>
      <p className="text-xs text-content-muted">{of.count != null ? t("payments", { count: of.count }) : days(of)}</p>
      <Link href={of.href} className="mt-1 inline-block py-1 text-sm text-accent">
        {t("source")} ›
      </Link>
    </section>
  );
}

// Of the two bars of a month, in the order of its values. The colours are those of the charts of the statements.
const SERIES = [
  { key: "income", color: "var(--series-1)" },
  { key: "spending", color: "var(--series-2)" },
] as const;

function Chart({ of }: { of: Of<"chart"> }) {
  const t = useTranslations("wealth.chat.card");
  const dates = useDates();
  const names = useNames();
  const days = useDays();
  const title = t(`figure.${of.figure}`);
  const over = of.figure === "income_spending";
  // Only the length of a bar is a number of this page: what is written is the exact text of the server.
  const most = Math.max(1, ...of.points.flatMap((point) => point.values.map((value) => Math.abs(Number(value)))));
  const part = (value: string) => `${(Math.max(0, Number(value)) / most) * 100}%`;
  return (
    <section aria-label={title} className="card card-chart space-y-2 p-3">
      <p className="text-xs text-content-muted">
        {title} · {days(of)}
      </p>
      {over ? (
        <>
          <p className="flex gap-3 text-xs text-content-muted">
            {SERIES.map(({ key, color }) => (
              <span key={key} className="flex items-center gap-1">
                <span aria-hidden="true" className="h-2.5 w-2.5 rounded-sm" style={{ background: color }} />
                {t(key)}
              </span>
            ))}
          </p>
          {/* A month under a month: a phone has no width for twelve pairs of amounts side by side. */}
          <ul className="space-y-2">
            {of.points.map((point) => {
              const [income, spending] = point.values.map((value) => money(value, of.currency));
              const month = dates.month(point.label);
              return (
                <li key={point.label} aria-label={t("month", { month, income, spending })}>
                  <p className="text-xs text-content-muted">{month}</p>
                  {SERIES.map(({ key, color }, at) => (
                    <p key={key} className="flex items-center gap-2">
                      <span className="min-w-0 flex-1">
                        <span className="block h-2 rounded-r" style={{ width: part(point.values[at]), background: color }} />
                      </span>
                      <span className="shrink-0 text-right text-xs tabular-nums">{[income, spending][at]}</span>
                    </p>
                  ))}
                </li>
              );
            })}
          </ul>
        </>
      ) : (
        <ul className="space-y-1.5">
          {of.points.map((point, at) => (
            <li key={at}>
              <span className="flex justify-between gap-3">
                <span className="min-w-0 break-words">{names.account(point.label)}</span>
                <span className="shrink-0 tabular-nums">{money(point.values[0], of.currency)}</span>
              </span>
              <span
                className="mt-0.5 block h-1.5 rounded-full"
                style={{ width: part(point.values[0]), background: SERIES[0].color }}
              />
            </li>
          ))}
        </ul>
      )}
      <Link href={of.href} className="inline-block py-1 text-sm text-accent">
        {t("source")} ›
      </Link>
    </section>
  );
}

function OneTransaction({ of }: { of: Of<"transaction"> }) {
  const t = useTranslations("wealth.chat.card");
  const dates = useDates();
  return (
    <section aria-label={t("transaction")} className="card card-list space-y-1.5 p-3">
      <p className="text-xs text-content-muted">
        {t("transaction")} · {dates.day(of.day)}
      </p>
      <p className="break-words font-semibold">{of.memo}</p>
      <ul className="divide-y">
        {of.lines.map((line, at) => (
          <li key={at} className="flex items-baseline justify-between gap-3 py-1.5">
            <span className="min-w-0 break-words">
              {line.text}
              <span className="block text-xs text-content-muted">
                {[dates.day(line.day), line.file].filter(Boolean).join(" · ")}
              </span>
            </span>
            <span className="shrink-0 tabular-nums">
              {signed(line.money_in ? line.amount : `-${line.amount}`, line.currency)}
            </span>
          </li>
        ))}
      </ul>
      <Link href={`/transactions/${of.transaction_id}`} className="inline-block py-1 text-accent">
        {t("open")} ›
      </Link>
    </section>
  );
}

function Missing({ of }: { of: Of<"missing"> }) {
  const t = useTranslations("wealth.chat.card");
  const days = useDays();
  const title = t(`missing.${of.what}.title`, { count: of.count ?? 0 });
  return (
    <section aria-label={title} className="card card-action space-y-2 p-3">
      <p className="font-semibold">{title}</p>
      <p className="break-words text-xs text-content-muted">
        {of.name ? t("first", { name: of.name }) : days(of)}
      </p>
      <Link href={of.href} className="btn-primary inline-flex items-center py-1 text-xs">
        {t(`missing.${of.what}.button`)}
      </Link>
    </section>
  );
}

export function AnswerCard({ of }: { of: Card }) {
  switch (of.kind) {
    case "metric":
      return <Metric of={of} />;
    case "chart":
      return <Chart of={of} />;
    case "transaction":
      return <OneTransaction of={of} />;
    default:
      return <Missing of={of} />;
  }
}
