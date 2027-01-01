"use client";

import { useTranslations } from "next-intl";

import { MoreMenu } from "@/components/MoreMenu";
import { ErrorAlert, PageHeader } from "@/components/ui";
import { useSignOut, useUser } from "@/lib/api/queries";

/** The menu as a page of a narrow screen. A wide one has it beside each of its pages, so this shows nothing there. */
export default function MorePage() {
  const t = useTranslations("app");
  const user = useUser();
  const signOut = useSignOut();
  return (
    <div className="lg:hidden">
      <PageHeader title={t("nav.more")} />
      {/* The account, who is signed in and the way out, ends the settings: the sidebar of a wider screen has them. */}
      <MoreMenu
        current="/more"
        account={
          <div className="card mt-2 flex items-center justify-between gap-3 px-4 py-3 text-sm md:hidden">
            <span className="min-w-0 truncate text-content-muted">{user.data?.email}</span>
            <button type="button" className="btn-secondary shrink-0 py-1 text-sm" onClick={() => signOut.mutate()}>
              {t("signOut")}
            </button>
          </div>
        }
      />
      {signOut.error && <ErrorAlert message={signOut.error.message} />}
    </div>
  );
}
