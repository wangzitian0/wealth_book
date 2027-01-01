import {
  Archive,
  ArrowLeftRight,
  Banknote,
  BookOpen,
  CalendarCheck,
  CandlestickChart,
  Download,
  FileText,
  Gem,
  House,
  Landmark,
  ListChecks,
  ListTodo,
  MessageSquare,
  Receipt,
  Rows3,
  Scale,
  SlidersHorizontal,
  Tags,
  Upload,
  Wallet,
  type LucideIcon,
} from "lucide-react";

import type en from "@/i18n/messages/en/app";

export interface NavItem {
  href: string;
  /** Its name, a key of `app.nav` of the messages. */
  label: keyof typeof en.nav;
  icon: LucideIcon;
  tab?: boolean;
  more?: "data" | "outside" | "settings";
  fromHome?: boolean;
  /** A page of More that the menu does not list: another page of it leads there. */
  unlisted?: boolean;
}

// The screens. A new screen is a folder of `app/(app)` and a line here. A tab stands in the sidebar of a wide screen
// and in the bar of a phone. The menu under More lists a screen in the group `more`. One `fromHome` is a part of
// Home, which leads to it, and the bell of every page leads to what is to do.
export const NAV: NavItem[] = [
  { href: "/", label: "home", icon: House, tab: true },
  { href: "/transactions", label: "audit", icon: ListTodo, tab: true },
  { href: "/chat", label: "chat", icon: MessageSquare, tab: true },
  { href: "/balance-sheet", label: "balanceSheet", icon: Scale, fromHome: true },
  { href: "/income-statement", label: "incomeStatement", icon: Receipt, fromHome: true },
  { href: "/cash-flow", label: "cashFlow", icon: Banknote, fromHome: true },
  { href: "/coverage", label: "coverage", icon: CalendarCheck, fromHome: true },
  { href: "/upload", label: "upload", icon: Upload },
  { href: "/todo", label: "todo", icon: ListChecks },
  // My data: what the person put in, and what they hold.
  { href: "/files", label: "files", icon: FileText, more: "data" },
  { href: "/accounts", label: "accounts", icon: Landmark, more: "data" },
  { href: "/assets", label: "assets", icon: Gem, more: "data" },
  { href: "/portfolio", label: "portfolio", icon: Wallet, more: "data" },
  // Double entry by hand: an advanced way to add a record, which Add leads to.
  { href: "/journal", label: "journal", icon: BookOpen, more: "data", unlisted: true },
  // Every line of every file: no page leads here, since a line is seen in its transaction.
  { href: "/rows", label: "rows", icon: Rows3, more: "data", unlisted: true },
  // Outside data: what the app reads from elsewhere.
  { href: "/rates", label: "rates", icon: ArrowLeftRight, more: "outside" },
  { href: "/prices", label: "prices", icon: CandlestickChart, more: "outside" },
  // Settings.
  { href: "/classification", label: "classification", icon: Tags, more: "settings" },
  { href: "/settings", label: "settings", icon: SlidersHorizontal, more: "settings" },
  { href: "/export", label: "export", icon: Download, more: "settings" },
  { href: "/reports", label: "reports", icon: Archive, more: "settings" },
];

/** The screen that a page is of: a page under a screen, as that of one file, is of that screen. */
export const screenOf = (path: string) => NAV.find((of) => path === of.href || path.startsWith(`${of.href}/`));
