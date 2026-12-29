"use client";

import { usePathname, useRouter } from "next/navigation";

import { AppShell, type NavItem } from "@/components/AppShell";
import { ErrorAlert, Loading } from "@/components/ui";
import { useRefreshReportsWhenFilesFinish, useSignOut, useUser } from "@/lib/api/queries";

// A new screen is a folder beside this file and a line here.
const NAV: NavItem[] = [
  { href: "/files", label: "Files" },
  { href: "/to-confirm", label: "To confirm" },
  { href: "/payers", label: "Payers" },
  { href: "/", label: "Reports" },
];

export default function SignedInLayout({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const pathname = usePathname();
  const user = useUser(); // a visitor without a session is sent to /login by the client
  const signOut = useSignOut(() => router.push("/login"));
  useRefreshReportsWhenFilesFinish();

  if (!user.data) {
    return (
      <div className="p-8">
        {user.error ? <ErrorAlert message={user.error.message} /> : <Loading label="Loading" />}
      </div>
    );
  }
  return (
    <AppShell
      nav={NAV}
      current={pathname}
      email={user.data.email}
      onSignOut={() => signOut.mutate()}
      error={signOut.error?.message}
    >
      {children}
    </AppShell>
  );
}
