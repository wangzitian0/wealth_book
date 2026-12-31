"use client";

import { usePathname } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { AppShell } from "@/components/AppShell";
import { NAV } from "@/components/navigation";
import { ErrorAlert, Loading } from "@/components/ui";
import {
  useCoverage,
  useFiles,
  useRefreshReportsWhenFilesFinish,
  useSignOut,
  useToConfirm,
  useUser,
} from "@/lib/api/queries";
import { todoCount } from "@/lib/todo";

import { AddSheet } from "./AddSheet";

export default function SignedInLayout({ children }: { children: React.ReactNode }) {
  const t = useTranslations("app");
  const pathname = usePathname();
  const user = useUser(); // a visitor without a session is sent to /login by the client
  const signOut = useSignOut();
  useRefreshReportsWhenFilesFinish();
  const files = useFiles().data; // the same list as that call reads
  const points = useToConfirm(user.data !== undefined).data;
  const held = useCoverage(user.data !== undefined).data?.items;
  const open = todoCount(points, held);
  const [adding, setAdding] = useState(false);

  if (!user.data) {
    return (
      <div className="p-8">
        {user.error ? <ErrorAlert message={user.error.message} /> : <Loading label={t("loading")} />}
      </div>
    );
  }
  return (
    <>
      <AppShell
        nav={NAV.map((item) => (item.href === "/todo" ? { ...item, count: open } : item))}
        current={pathname}
        email={user.data.email}
        onSignOut={() => signOut.mutate()}
        onAdd={() => setAdding(true)}
        error={signOut.error?.message}
        files={files}
      >
        {children}
      </AppShell>
      {adding && <AddSheet onClose={() => setAdding(false)} />}
    </>
  );
}
