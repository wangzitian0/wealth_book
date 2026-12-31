// The period of the reports. The address of the page holds it, so that a reload and a link show the same:
// `period` is a preset (none is `All`), `end` its last day (none is today), and `start` makes it a period of one's own.

export const PRESETS = ["1M", "1Q", "1Y", "YTD", "3Y", "All"] as const;
export type Preset = (typeof PRESETS)[number];

/** How many months one step back or forth moves a preset. */
const MONTHS: Record<Exclude<Preset, "All">, number> = { "1M": 1, "1Q": 3, "1Y": 12, YTD: 12, "3Y": 36 };

export interface Period {
  /** None for a period of one's own. */
  preset: Preset | null;
  start: string;
  end: string;
  /** The last day of the period before this one. None for `All` and for a period of one's own. */
  previousEnd: string | null;
  /** The last day of the period after this one: `""` for the one that ends today, none where there is no next one. */
  nextEnd: string | null;
}

/** A day of this browser's calendar, as the server writes days: `2026-03-31`. */
export function iso(date: Date): string {
  const two = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${two(date.getMonth() + 1)}-${two(date.getDate())}`;
}

export const today = () => iso(new Date());

function local(value: string): Date {
  const [year, month, day] = value.split("-").map(Number);
  return new Date(year, month - 1, day);
}

/** The value if it is a day that the calendar has, else nothing. */
function calendarDay(value: string | null): string {
  return value && /^\d{4}-\d{2}-\d{2}$/.test(value) && iso(local(value)) === value ? value : "";
}

/** The day whose close prices `value`: the one before it. */
export function dayBefore(value: string): string {
  const date = local(value);
  date.setDate(date.getDate() - 1);
  return iso(date);
}

/** `firstDay` is the first day of the books up to the end: `All` starts there. */
export function readPeriod(params: Pick<URLSearchParams, "get">, now: Date, firstDay?: string | null): Period {
  const asOfNow = iso(now);
  const given = calendarDay(params.get("end"));
  const end = given || asOfNow;
  const custom = calendarDay(params.get("start"));
  // Also one that starts after it ends: the server says so, and no other days are shown in its place.
  if (custom) return { preset: null, start: custom, end, previousEnd: null, nextEnd: null };

  const preset = PRESETS.find((each) => each === params.get("period")) ?? "All";
  const last = local(end);
  const year = last.getFullYear();
  if (preset === "All") {
    const start = firstDay && firstDay <= end ? firstDay : `${year}-01-01`;
    return { preset, start, end, previousEnd: null, nextEnd: null };
  }
  const start = iso(preset === "YTD" ? new Date(year, 0, 1) : new Date(year, last.getMonth() - MONTHS[preset] + 1, 1));
  let nextEnd: string | null = null;
  if (end < asOfNow) {
    const next = iso(
      preset === "YTD" ? new Date(year + 1, 11, 31) : new Date(year, last.getMonth() + MONTHS[preset] + 1, 0),
    );
    nextEnd = next >= asOfNow ? "" : next;
  }
  return { preset, start, end, previousEnd: dayBefore(start), nextEnd };
}
