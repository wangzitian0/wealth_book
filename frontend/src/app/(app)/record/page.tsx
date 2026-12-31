"use client";

import { useTranslations } from "next-intl";

import { RecordForm } from "@/components/record/RecordForm";
import { PageHeader } from "@/components/ui";

export default function RecordPage() {
  const t = useTranslations("pages.record");
  return (
    <div className="space-y-4">
      <PageHeader title={t("title")} description={t("description")} />
      <RecordForm />
    </div>
  );
}
