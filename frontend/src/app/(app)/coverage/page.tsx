"use client";

import { useTranslations } from "next-intl";
import { useCallback, useState } from "react";

import { Coverage } from "@/components/files/Coverage";
import { SendFiles } from "@/components/files/SendFiles";
import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useCoverage } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";

export default function CoveragePage() {
  const t = useTranslations("pages.coverage");
  const title = useTranslations("files.coverage");
  const dates = useDates();
  const coverage = useCoverage();
  const [wanted, setWanted] = useState<{ name: string; month: string }>();
  const close = useCallback(() => setWanted(undefined), []);
  return (
    <div className="space-y-4">
      <PageHeader title={title("title")} description={t("description")} />
      {coverage.error && <ErrorAlert message={coverage.error.message} />}
      {coverage.data ? (
        <Coverage report={coverage.data} onUpload={(name, month) => setWanted({ name, month })} />
      ) : (
        !coverage.error && <Loading label={t("loading")} />
      )}
      {wanted && (
        <Sheet title={t("uploadTitle", { name: wanted.name, month: dates.month(wanted.month) })} onClose={close}>
          <SendFiles onClose={close} />
        </Sheet>
      )}
    </div>
  );
}
