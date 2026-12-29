"use client";

import { usePathname } from "next/navigation";

import { AppShell, type NavItem } from "@/components/AppShell";
import { ErrorAlert, Loading } from "@/components/ui";
import { useRefreshReportsWhenFilesFinish, useSignOut, useToConfirm, useUser } from "@/lib/api/queries";

// A new screen is a folder beside this file and a line here.
const NAV: NavItem[] = [
  { href: "/files", label: "Files" },
  { href: "/to-confirm", label: "To confirm" },
  { href: "/payers", label: "Payers" },
  { href: "/journal", label: "Journal" },
  { href: "/accounts", label: "Accounts" },
  { href: "/values", label: "Values" },
  { href: "/portfolio", label: "Portfolio" },
  { href: "/", label: "Reports" },
  { href: "/chat", label: "Chat" },
  { href: "/settings", label: "Settings" },
];

export default function SignedInLayout({ children }: { children: React.ReactNode }) {
  const pathname = usePathname();
  const user = useUser(); // a visitor without a session is sent to /login by the client
  const signOut = useSignOut();
  useRefreshReportsWhenFilesFinish();
  const open = useToConfirm(user.data !== undefined).data?.length;

  if (!user.data) {
    return (
      <div className="p-8">
        {user.error ? <ErrorAlert message={user.error.message} /> : <Loading label="Loading" />}
      </div>
    );
  }
  return (
    <AppShell
      nav={NAV.map((item) => (item.href === "/to-confirm" ? { ...item, count: open } : item))}
      current={pathname}
      email={user.data.email}
      onSignOut={() => signOut.mutate()}
      error={signOut.error?.message}
    >
      {children}
    </AppShell>
  );
}
