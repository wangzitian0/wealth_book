import type { NavItem } from "./AppShell";

// The screens. A new screen is a folder of `app/(app)` and a line here.
// A phone has room for one row of tabs: those marked `tab`, and More for the rest.
export const NAV: NavItem[] = [
  { href: "/files", label: "Files", tab: true },
  { href: "/to-confirm", label: "To confirm", tab: true },
  { href: "/payers", label: "Payers" },
  { href: "/journal", label: "Journal" },
  { href: "/accounts", label: "Accounts" },
  { href: "/values", label: "Values" },
  { href: "/portfolio", label: "Portfolio" },
  { href: "/", label: "Reports", tab: true },
  { href: "/chat", label: "Chat", tab: true },
  { href: "/settings", label: "Settings" },
];
