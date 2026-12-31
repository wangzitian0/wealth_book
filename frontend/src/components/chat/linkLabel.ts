// The links under an answer: the server names the pages in English, and their address says which pages they are.

import { useLocale, useTranslations } from "next-intl";

import type { Message } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";

type Link = Message["links"][number];

const PAGES = { "/files": "files", "/accounts": "accounts", "/transactions": "transactions" } as const;
const REPORTS = {
  "/balance-sheet": "balanceSheet",
  "/income-statement": "incomeStatement",
  "/cash-flow": "cashFlow",
  "/reports": "holdings",
} as const;
/** The reports of one day: the others are of a period. */
const OF_A_DAY: readonly string[] = ["balanceSheet", "holdings"];

export function useLinkLabel() {
  const locale = useLocale();
  const t = useTranslations("wealth.chat.link");
  const dates = useDates();

  return ({ href, label }: Link) => {
    // In English the words of the server stand.
    if (locale === "en") return label;
    const [path, query] = href.split("?");
    if (path in PAGES) return t(PAGES[path as keyof typeof PAGES]);
    // The link to what is open says how much is.
    if (path === "/todo") {
      const open = /^(\d+) open$/.exec(label);
      return open ? t("open", { count: open[1] }) : t("todo");
    }
    if (!(path in REPORTS)) return label;
    const name = REPORTS[path as keyof typeof REPORTS];
    const days = new URLSearchParams(query);
    const [start, end] = [days.get("start"), days.get("end")];
    if (!start || !end) return label;
    const report = t(name);
    if (OF_A_DAY.includes(name)) return t("onDay", { report, day: dates.day(end) });
    return t("period", { report, start: dates.day(start), end: dates.day(end) });
  };
}
