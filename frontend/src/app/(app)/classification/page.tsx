"use client";

// Where money belongs: the payees that wait for a word, what a person said of payees, what the model judged again, and
// the trees that money is filed in.

import { useTranslations } from "next-intl";

import { AllPayers } from "@/components/classification/AllPayers";
import { Judged } from "@/components/classification/Judged";
import { PayeeRules } from "@/components/classification/PayeeRules";
import { ToSort } from "@/components/classification/ToSort";
import { CategoryNodes } from "@/components/tags/CategoryNodes";
import { LabelTrees } from "@/components/tags/LabelTrees";
import { PageHeader } from "@/components/ui";

export default function ClassificationPage() {
  const t = useTranslations("transactions.classification");
  return (
    <div className="space-y-4">
      <PageHeader title={t("title")} />
      <Judged />
      <ToSort />
      <AllPayers />
      <PayeeRules />
      <CategoryNodes />
      <LabelTrees />
    </div>
  );
}
