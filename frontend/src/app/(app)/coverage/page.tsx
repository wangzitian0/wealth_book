"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useCallback, useState } from "react";

import { Coverage } from "@/components/files/Coverage";
import { DocSheet } from "@/components/files/DocSheet";
import { SendFiles } from "@/components/files/SendFiles";
import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useGaps } from "@/lib/api/pages";
import { useCoverage, useFileHeaders, useFiles } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { today } from "@/lib/period";

export default function CoveragePage() {
  const t = useTranslations("pages.coverage");
  const title = useTranslations("files.coverage");
  const router = useRouter();
  const dates = useDates();
  const coverage = useCoverage();
  const files = useFiles();
  const headers = useFileHeaders(files.data);
  const first = coverage.data?.items.flatMap((of) => of.months).sort()[0];
  const gaps = useGaps(first && `${first}-01`, today());
  const [wanted, setWanted] = useState<{ name: string; month: string }>();
  const [open, setOpen] = useState<string>();
  const close = useCallback(() => setWanted(undefined), []);
  const shut = useCallback(() => setOpen(undefined), []);
  const failed = coverage.error ?? gaps.error;
  return (
    <div className="space-y-4">
      <PageHeader title={title("title")} />
      {failed && <ErrorAlert message={failed.message} />}
      {coverage.data ? (
        <Coverage
          report={coverage.data}
          gaps={gaps.data}
          headers={headers.data ?? []}
          onUpload={(name, month) => setWanted({ name, month })}
          onUploadAll={() => router.push("/upload")}
          onOpen={setOpen}
        />
      ) : (
        !coverage.error && <Loading label={t("loading")} />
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
