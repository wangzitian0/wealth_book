import {
  Archive,
  Banknote,
  BarChart3,
  BookOpen,
  CalendarCheck,
  Download,
  FileText,
  Gem,
  Landmark,
  ListChecks,
  MessageSquare,
  PencilLine,
  Receipt,
  Rows3,
  Scale,
  ScanSearch,
  SlidersHorizontal,
  Tags,
  Wallet,
} from "lucide-react";

import type { NavItem } from "./AppShell";

// The screens. A new screen is a folder of `app/(app)` and a line here.
// A phone has room for one row of tabs: those marked `tab`, and More for the rest.
export const NAV: NavItem[] = [
  { href: "/", label: "home", icon: BarChart3, tab: true },
  { href: "/transactions", label: "audit", icon: ScanSearch, tab: true },
  { href: "/chat", label: "chat", icon: MessageSquare, tab: true },
  { href: "/balance-sheet", label: "balanceSheet", icon: Scale },
  { href: "/income-statement", label: "incomeStatement", icon: Receipt },
  { href: "/cash-flow", label: "cashFlow", icon: Banknote },
  { href: "/todo", label: "todo", icon: ListChecks },
  { href: "/record", label: "record", icon: PencilLine },
  { href: "/files", label: "files", icon: FileText },
  { href: "/coverage", label: "coverage", icon: CalendarCheck },
  { href: "/rows", label: "rows", icon: Rows3 },
  { href: "/classification", label: "classification", icon: Tags },
  { href: "/journal", label: "journal", icon: BookOpen },
  { href: "/accounts", label: "accounts", icon: Landmark },
  { href: "/assets", label: "assets", icon: Gem },
  { href: "/portfolio", label: "portfolio", icon: Wallet },
  { href: "/reports", label: "reports", icon: Archive },
  { href: "/export", label: "export", icon: Download },
  { href: "/settings", label: "settings", icon: SlidersHorizontal },
];
