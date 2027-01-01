// The cash flow of a frozen package: what each label came to. The cash flow page shows the one of the books.

import { useTranslations } from "next-intl";

import type { CashFlow as Report } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { useNames } from "@/lib/names";

import { Section, type Row } from "./Section";

export function CashFlow({ report }: { report: Report }) {
  const { currency, summary } = report;
  const t = useTranslations("statements");
  const { day } = useDates();
  const { path, account } = useNames();
  const inOwn = (of: { native_amount: string; source_currency: string }) =>
    of.source_currency === currency ? undefined : { amount: of.native_amount, currency: of.source_currency };
  const rows: Row[] = [
    ...report.lines.map((line) => ({
      key: line.line_id,
      label: path(line.description),
      amount: line.amount,
      native: inOwn(line),
      toConfirm: !line.confirmed,
    })),
    ...(report.unexplained_of ?? []).map((of) => ({
      key: `unexplained ${of.account_id} ${of.source_currency}`,
      label: t("cashFlow.unexplainedOf", { name: account(of.name) }),
      amount: of.amount,
      native: inOwn(of),
    })),
    ...(report.statement_difference_of ?? []).map((of) => ({
      key: `statement ${of.account_id} ${of.source_currency}`,
      label: t("cashFlow.statementOf", { name: account(of.name) }),
      amount: of.amount,
      native: inOwn(of),
    })),
  ];
  return (
    <div className="space-y-4">
      <p className="text-sm text-content-muted">
        {t("daysIn", { start: day(report.start_date), end: day(report.end_date), currency })}
      </p>
      <Section
        title={t("cashFlow.byLabel")}
        currency={currency}
        rows={rows}
        total={{ label: t("cashFlow.net"), amount: summary.net_cash_flow }}
      />
      <Section
        title={t("cashFlow.cash")}
        currency={currency}
        rows={[{ key: "beginning", label: t("cashFlow.opening"), amount: summary.beginning_cash }]}
        total={{ label: t("cashFlow.closing"), amount: summary.ending_cash }}
      />
    </div>
  );
}
