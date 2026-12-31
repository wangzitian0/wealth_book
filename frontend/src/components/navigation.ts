import {
  Archive,
  Banknote,
  BarChart3,
  BookOpen,
  FileText,
  Gem,
  Landmark,
  ListChecks,
  MessageSquare,
  Receipt,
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
  { href: "/", label: "首页", icon: BarChart3, tab: true },
  { href: "/transactions", label: "审计", icon: ScanSearch, tab: true },
  { href: "/chat", label: "聊天", icon: MessageSquare, tab: true },
  { href: "/balance-sheet", label: "资产负债表", icon: Scale },
  { href: "/income-statement", label: "利润表", icon: Receipt },
  { href: "/cash-flow", label: "现金流量表", icon: Banknote },
  { href: "/todo", label: "要你处理", icon: ListChecks },
  { href: "/files", label: "文件", icon: FileText },
  { href: "/tags", label: "标签", icon: Tags },
  { href: "/journal", label: "手工记账", icon: BookOpen },
  { href: "/accounts", label: "账户", icon: Landmark },
  { href: "/values", label: "资产价值", icon: Gem },
  { href: "/portfolio", label: "投资", icon: Wallet },
  { href: "/reports", label: "持仓与报告包", icon: Archive },
  { href: "/settings", label: "设置", icon: SlidersHorizontal },
];
