// Which months the files cover, worked out from what each account's files hold. An account is expected from the first
// month that a file of it holds.

import { useLocale, useTranslations } from "next-intl";

import type { Locale } from "@/i18n/locale";
import type { Coverage } from "@/lib/api/queries";
import { today } from "@/lib/period";

export type Held = Coverage["items"][number];
export type State = "full" | "partial" | "none";

/** The months from the day `start` to the day `end`, as `2026-01`. */
export function monthsBetween(start: string, end: string): string[] {
  const [first, last] = [start, end].map((day) => Number(day.slice(0, 4)) * 12 + Number(day.slice(5, 7)) - 1);
  return Array.from({ length: Math.max(last - first + 1, 0) }, (_, at) => {
    const of = first + at;
    return `${Math.floor(of / 12)}-${String((of % 12) + 1).padStart(2, "0")}`;
  });
}

/** The month that ended last, as `2026-03`. */
export function lastMonth(): string {
  const [year, month] = today().split("-").map(Number);
  return month === 1 ? `${year - 1}-12` : `${year}-${String(month - 1).padStart(2, "0")}`;
}

/** The months of these that are over and that no file of an account holds, by account: a month that has not ended is
 * not missing. */
export function missingIn(held: Held[], months: string[]) {
  const due = lastMonth();
  return unheld(
    held,
    months.filter((month) => month <= due),
  );
}

/** The months of these that no file of an account holds, by account, from the first one that a file of it holds. */
function unheld(held: Held[], months: string[]): { account_id: string; name: string; months: string[] }[] {
  return held
    .map(({ account_id, name, months: has }) => ({
      account_id,
      name,
      months: months.filter((of) => has.length > 0 && of >= has[0] && !has.includes(of)),
    }))
    .filter((of) => of.months.length > 0);
}

export function stateOf(held: Held[], months: string[]): State {
  const expected = held.flatMap((of) => months.filter((month) => of.months.length > 0 && month >= of.months[0]));
  if (expected.length === 0) return "none";
  const missing = unheld(held, months).reduce((sum, of) => sum + of.months.length, 0);
  return missing === 0 ? "full" : missing === expected.length ? "none" : "partial";
}

/** What the files cover of each of the twelve months of a year. */
export function monthsHeld(held: Held[], year: string): State[] {
  return Array.from({ length: 12 }, (_, at) => stateOf(held, [`${year}-${String(at + 1).padStart(2, "0")}`]));
}

/** The year that an opening line speaks of: that of the latest month, up to the day `end`, that is over and that a
 * file holds; else that of `end`. */
export function yearToSpeakOf(held: Held[], end: string): string {
  const until = [lastMonth(), end.slice(0, 7)].sort()[0];
  const latest = held
    .flatMap((of) => of.months)
    .filter((month) => month <= until)
    .sort()
    .at(-1);
  return (latest ?? end).slice(0, 4);
}

/** The month that the balance of an account is carried from at the end of `end`; null where a file holds that month. */
export function carriedFrom(held: Held[], accountId: string, currency: string, end: string): string | null {
  const of = held.find((each) => each.account_id === accountId && each.currency === currency);
  if (!of || of.months.includes(end.slice(0, 7))) return null;
  return of.months.filter((month) => month < end.slice(0, 7)).at(-1) ?? null;
}

const shortMonth = (month: string) => new Date(`${month}-01T00:00:00`).toLocaleDateString("en-US", { month: "short" });

/** Months in a row as one span. `said`: the year that the reader has been told already. */
function english(first: string, last: string, said?: string): string {
  const [from, to] = [first.slice(0, 4), last.slice(0, 4)];
  if (from !== to) return `${shortMonth(first)} ${from}–${shortMonth(last)} ${to}`;
  const span = first === last ? shortMonth(first) : `${shortMonth(first)}–${shortMonth(last)}`;
  return from === said ? span : `${span} ${from}`;
}

function chinese(first: string, last: string, said?: string): string {
  const before = first.slice(0, 4) === said ? "" : `${first.slice(0, 4)}年`;
  if (first === last) return `${before}${Number(first.slice(5))}月`;
  const after = last.slice(0, 4) === first.slice(0, 4) ? "" : `${last.slice(0, 4)}年`;
  return `${before}${Number(first.slice(5))}–${after}${Number(last.slice(5))}月`;
}

/** `2026-02` to `2026-04` and `2026-07`, as `Feb–Apr 2026, Jul 2026` or `2026年2–4月、7月`. */
export function monthsText(months: string[], locale: Locale, year?: string): string {
  const runs: string[][] = [];
  for (const month of [...months].sort()) {
    const run = runs.at(-1);
    if (run && monthsBetween(`${run.at(-1)}-01`, `${month}-01`).length === 2) run.push(month);
    else runs.push([month]);
  }
  const ends = runs.map((run) => [run[0], run.at(-1) as string]);
  if (locale === "en") return ends.map(([first, last]) => english(first, last, year)).join(", ");
  // Chinese says a year before its months, once: what follows is of that year until another one is said.
  return ends.map(([first, last], at) => chinese(first, last, at ? ends[at - 1][1].slice(0, 4) : year)).join("、");
}

/** How much there is to upload, in words: the months that are missing, and the accounts that are behind. */
export function useToUpload() {
  const t = useTranslations("files.coverage");
  return ({ missing, behind }: { missing: number; behind: unknown[] }) =>
    [missing > 0 && t("headline", { count: missing }), behind.length > 0 && t("behind", { count: behind.length })]
      .filter(Boolean)
      .join(" · ");
}

/** The months and the marks of their states, in the language of the page. */
export function useCoverageText() {
  const locale = useLocale();
  const t = useTranslations("files");
  return {
    months: (months: string[], year?: string) => monthsText(months, locale, year),
    mark: (state: State) => t(`mark.${state}`),
  };
}
