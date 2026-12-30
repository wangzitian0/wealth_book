import {
  Banknote,
  BarChart3,
  BookOpen,
  FileText,
  Gem,
  Landmark,
  ListChecks,
  MessageSquare,
  ScanSearch,
  SlidersHorizontal,
  Tags,
  Users,
  Wallet,
} from "lucide-react";

import type { NavItem } from "./AppShell";

// The screens. A new screen is a folder of `app/(app)` and a line here.
// A phone has room for one row of tabs: those marked `tab`, and More for the rest.
export const NAV: NavItem[] = [
  { href: "/", label: "首页", icon: BarChart3, tab: true },
  { href: "/transactions", label: "审计", icon: ScanSearch, tab: true },
  { href: "/chat", label: "聊天", icon: MessageSquare, tab: true },
  { href: "/cash-flow", label: "现金流量表", icon: Banknote },
  { href: "/files", label: "文件", icon: FileText },
  { href: "/to-confirm", label: "待确认", icon: ListChecks },
  { href: "/tags", label: "标签", icon: Tags },
  { href: "/payers", label: "收款方", icon: Users },
  { href: "/journal", label: "手工记账", icon: BookOpen },
  { href: "/accounts", label: "账户", icon: Landmark },
  { href: "/values", label: "资产价值", icon: Gem },
  { href: "/portfolio", label: "投资", icon: Wallet },
  { href: "/settings", label: "设置", icon: SlidersHorizontal },
];
