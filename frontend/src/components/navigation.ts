import {
  BarChart3,
  BookOpen,
  FileText,
  Gem,
  Landmark,
  ListChecks,
  MessageSquare,
  SlidersHorizontal,
  Users,
  Wallet,
} from "lucide-react";

import type { NavItem } from "./AppShell";

// The screens. A new screen is a folder of `app/(app)` and a line here.
// A phone has room for one row of tabs: those marked `tab`, and More for the rest.
export const NAV: NavItem[] = [
  { href: "/files", label: "Files", icon: FileText, tab: true },
  { href: "/to-confirm", label: "To confirm", icon: ListChecks, tab: true },
  { href: "/payers", label: "Payers", icon: Users },
  { href: "/journal", label: "Journal", icon: BookOpen },
  { href: "/accounts", label: "Accounts", icon: Landmark },
  { href: "/values", label: "Values", icon: Gem },
  { href: "/portfolio", label: "Portfolio", icon: Wallet },
  { href: "/", label: "Reports", icon: BarChart3, tab: true },
  { href: "/chat", label: "Chat", icon: MessageSquare, tab: true },
  { href: "/settings", label: "Settings", icon: SlidersHorizontal },
];
