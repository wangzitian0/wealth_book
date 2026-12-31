"use client";

// All that is stored of a person as one ZIP, and the three statements of a period as CSV.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { PageHeader } from "@/components/ui";
import { today } from "@/lib/period";

export default function ExportPage() {
  const t = useTranslations("pages.export");
  const [end, setEnd] = useState(today);
  const [start, setStart] = useState(() => `${today().slice(0, 4)}-01-01`);
  const period = new URLSearchParams({ start_date: start, end_date: end });
  const statements = [
    { name: t("balanceSheet"), href: `/api/reports/balance-sheet/export?${new URLSearchParams({ as_of_date: end })}` },
    { name: t("incomeStatement"), href: `/api/reports/income-statement/export?${period}` },
    { name: t("cashFlow"), href: `/api/reports/cash-flow/export?${period}` },
  ];
  return (
    <div className="space-y-4">
      <PageHeader title={t("title")} description={t("description")} />
      <section aria-label={t("all")} className="card space-y-3 p-4 text-sm">
        <h2 className="font-semibold">{t("all")}</h2>
        <p className="text-content-muted">{t("allHelp")}</p>
        <a href="/api/export" download className="btn-primary inline-block text-sm">
          {t("downloadAll")}
        </a>
      </section>
      <section aria-label={t("statements")} className="card space-y-3 p-4 text-sm">
        <h2 className="font-semibold">{t("statements")}</h2>
        <p className="text-content-muted">{t("statementsHelp")}</p>
        <div className="flex flex-wrap gap-3">
          <label className="flex items-center gap-1.5">
            {t("from")}
            <input type="date" className="input py-1 text-sm" value={start} max={end} onChange={(e) => setStart(e.target.value)} />
          </label>
          <label className="flex items-center gap-1.5">
            {t("to")}
            <input type="date" className="input py-1 text-sm" value={end} min={start} onChange={(e) => setEnd(e.target.value)} />
          </label>
        </div>
        {start && end && start <= end && (
          <div className="flex flex-wrap gap-2">
            {statements.map((of) => (
              <a key={of.name} href={of.href} download className="btn-secondary text-sm">
                {of.name}
              </a>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
