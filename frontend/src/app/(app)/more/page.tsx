"use client";

import { useTranslations } from "next-intl";

import { MoreMenu } from "@/components/MoreMenu";
import { PageHeader } from "@/components/ui";

/** The menu as a page of a narrow screen. A wide one has it beside each of its pages, so this shows nothing there. */
export default function MorePage() {
  const t = useTranslations("app.nav");
  return (
    <div className="lg:hidden">
      <PageHeader title={t("more")} />
      <MoreMenu current="/more" />
    </div>
  );
}
