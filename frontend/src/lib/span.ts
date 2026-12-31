// A month, a quarter or a year: the periods of home, the audit and the statement pages. The address of a page holds its
// first and last day, so that a reload and a link show the same, and the tab keeps what was chosen last, so that the
// next of these pages shows that too.

import { useTranslations } from "next-intl";
import { useSyncExternalStore } from "react";

import { useDates } from "@/lib/dates";

export type By = "m" | "q" | "y";

export interface Days {
  by: By | null; // null: days that are no month, quarter or year
  start: string;
  end: string;
}

/** Days with what they are called in the language of the page. */
export type Span = Days & { label: string };

const LENGTH: Record<By, number> = { m: 1, q: 3, y: 12 };

const two = (value: number) => String(value).padStart(2, "0");

/** The last day of a month; `month` may run over the year. */
function lastDay(year: number, month: number): string {
  const day = new Date(Date.UTC(year, month, 0));
  return `${day.getUTCFullYear()}-${two(day.getUTCMonth() + 1)}-${two(day.getUTCDate())}`;
}

/** The month, quarter or year that holds a day, `steps` further on. */
export function spanOf(by: By, day: string, steps = 0): Days {
  const [year, month] = day.split("-").map(Number);
  const length = LENGTH[by];
  const first = (year * 12 + month - 1 - ((month - 1) % length)) + steps * length;
  const [y, m] = [Math.floor(first / 12), (first % 12) + 1];
  return { by, start: `${y}-${two(m)}-01`, end: lastDay(y, m + length - 1) };
}

/** Which quarter of its year a day is in. */
export const quarterOf = (day: string) => String(Math.ceil(Number(day.slice(5, 7)) / 3));

const DAY = /^\d{4}-\d{2}-\d{2}$/;

/** The days that the address asks for, else the month of `latest`. */
export function readSpan(params: Pick<URLSearchParams, "get">, latest: string): Days {
  const [start, end] = [params.get("start"), params.get("end")];
  if (!start || !end || !DAY.test(start) || !DAY.test(end)) return spanOf("m", latest);
  const found = (["m", "q", "y"] as const).map((by) => spanOf(by, start)).find((of) => of.start === start && of.end === end);
  return found ?? { by: null, start, end };
}

const KEPT = "period"; // signing out clears it with the rest of what the tab kept
const listeners = new Set<() => void>();

function heard(changed: () => void) {
  listeners.add(changed);
  return () => listeners.delete(changed);
}

export function choose({ start, end }: Days) {
  sessionStorage.setItem(KEPT, new URLSearchParams({ start, end }).toString());
  listeners.forEach((changed) => changed());
}

/** The days that were chosen last, as an address has them; none while the server renders. */
export const useChosen = () => useSyncExternalStore(heard, () => sessionStorage.getItem(KEPT), () => null);

/** Gives days their name in the language of the page. */
export function useNamedSpan() {
  const t = useTranslations("statements.period");
  const { day, month } = useDates();
  const label = ({ by, start, end }: Days) => {
    const year = start.slice(0, 4);
    if (by === "m") return month(start);
    if (by === "q") return t("quarterOfYear", { year, quarter: quarterOf(start) });
    if (by === "y") return t("year", { year });
    return t("days", { start: day(start), end: day(end) });
  };
  return (days: Days): Span => ({ ...days, label: label(days) });
}
