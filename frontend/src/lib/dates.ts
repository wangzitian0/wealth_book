// Days, months and moments as each language writes them. Chinese leaves out the year when it is this one.

import { useLocale } from "next-intl";

import type { Locale } from "@/i18n/locale";

import { day, moment, month } from "./format";

const year = (of: number, now: Date) => (of === now.getFullYear() ? "" : `${of}年`);

/** `2026-01-05` as `Jan 5, 2026` or `1月5日`. */
export function dayText(value: string, locale: Locale, now = new Date()): string {
  if (locale === "en") return day(value);
  const [of, months, days] = value.split("-").map(Number);
  return `${year(of, now)}${months}月${days}日`;
}

/** `2026-01` or a day of it, as `Jan 2026` or `2026年1月`. */
export function monthText(value: string, locale: Locale): string {
  if (locale === "en") return month(`${value.slice(0, 7)}-01`);
  const [of, months] = value.split("-").map(Number);
  return `${of}年${months}月`;
}

/** A moment of the server, as the reader's clock shows it. */
export function momentText(value: string, locale: Locale, now = new Date()): string {
  if (locale === "en") return moment(value);
  const at = new Date(value);
  const time = [at.getHours(), at.getMinutes()].map((part) => String(part).padStart(2, "0")).join(":");
  return `${year(at.getFullYear(), now)}${at.getMonth() + 1}月${at.getDate()}日 ${time}`;
}

/** The three, in the language of the page. */
export function useDates() {
  const locale = useLocale();
  return {
    day: (value: string) => dayText(value, locale),
    month: (value: string) => monthText(value, locale),
    moment: (value: string) => momentText(value, locale),
  };
}
