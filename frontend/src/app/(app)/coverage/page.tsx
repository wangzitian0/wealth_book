"use client";

// The statements that are missing; with `?account=` the detail of one account. The address holds the account and the
// year, so that the way back and a reload show the same.

import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useCallback, useState } from "react";

import { AccountCoverage, Overview } from "@/components/files/Coverage";
import { DocSheet } from "@/components/files/DocSheet";
import { SendFiles } from "@/components/files/SendFiles";
import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useGaps } from "@/lib/api/pages";
import { useCoverage, useFileHeaders, useFiles } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { today } from "@/lib/period";
import { missingStatements } from "@/lib/todo";

function CoveragePage() {
  const t = useTranslations("pages.coverage");
  const title = useTranslations("files.coverage");
  const router = useRouter();
  const params = useSearchParams();
  const dates = useDates();
  const coverage = useCoverage();
  const files = useFiles();
  const headers = useFileHeaders(files.data);
  const held = coverage.data?.items ?? [];
  const first = held.flatMap((of) => of.months).sort()[0];
  const gaps = useGaps(first && `${first}-01`, today());
  const [wanted, setWanted] = useState<{ name: string; month: string }>();
  const [open, setOpen] = useState<string>();
  const close = useCallback(() => setWanted(undefined), []);
  const shut = useCallback(() => setOpen(undefined), []);
  const failed = coverage.error ?? gaps.error;

  // The years from the first statement to this one; without a choice, the latest that has a month to speak of.
  const spoken = [...held.flatMap((of) => of.months), ...missingStatements(held).flatMap((of) => of.months)].sort();
  const now = Number(today().slice(0, 4));
  const from = Number(first?.slice(0, 4) ?? now);
  const chosen = Number(params.get("year") ?? spoken.at(-1)?.slice(0, 4) ?? now);
  const year = Math.min(Math.max(chosen || now, from), now);
  const account = params.get("account");
  const address = (id: string | null, of: number) => `/coverage?${id ? `account=${id}&` : ""}year=${of}`;
  const years = { year, from, to: now, onYear: (of: number) => router.replace(address(account, of)) };

  return (
    <div className="space-y-4">
      {!account && <PageHeader title={title("title")} />}
      {failed && <ErrorAlert message={failed.message} />}
      {!coverage.data ? (
        !coverage.error && <Loading label={t("loading")} />
      ) : account ? (
        <AccountCoverage
          id={account}
          items={held}
          gaps={gaps.data}
          headers={headers.data ?? []}
          years={years}
          back={address(null, year)}
          onUpload={(name, month) => setWanted({ name, month })}
          onUploadAll={() => router.push("/upload")}
          onOpen={setOpen}
        />
      ) : (
        <Overview items={held} gaps={gaps.data} years={years} hrefOf={(id) => address(id, year)} />
      )}
      {wanted && (
        <Sheet title={t("uploadTitle", { name: wanted.name, month: dates.month(wanted.month) })} onClose={close}>
          <SendFiles onClose={close} />
        </Sheet>
      )}
      {open && <DocSheet fileId={open} onClose={shut} />}
    </div>
  );
}

export default function Page() {
  return (
    <Suspense>
      <CoveragePage />
    </Suspense>
  );
}
