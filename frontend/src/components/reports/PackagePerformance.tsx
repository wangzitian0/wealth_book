// The investment performance section of a package: the returns, the gains and each security's part in them.

import { useTranslations } from "next-intl";

import { Performance } from "@/components/portfolio/Performance";
import { Shares } from "@/components/portfolio/Shares";
import type { Package } from "@/lib/api/queries";
import { money, plain } from "@/lib/format";

type Report = NonNullable<Package["document"]["investment_performance"]>;

const FIGURES = ["value", "cost", "unrealized_gain", "realized_gain", "dividends"] as const;

export function PackagePerformance({ report }: { report: Report }) {
  const { currency, securities } = report;
  const t = useTranslations("statements");
  const amount = (value: string | null) => (value === null ? t("performance.unknown") : money(value, currency));
  return (
    <div className="space-y-4">
      <Performance report={report} />
      <dl className="card divide-y text-sm">
        {(
          [
            [t("performance.realizedInPeriod"), report.realized_gain],
            [t("performance.unrealizedAtEnd"), report.unrealized_gain],
          ] as const
        ).map(([label, value]) => (
          <div key={label} className="flex justify-between gap-3 px-4 py-2">
            <dt className="text-content-muted">{label}</dt>
            <dd className="font-semibold tabular-nums">{amount(value)}</dd>
          </div>
        ))}
      </dl>
      {securities.length > 0 && (
        <ul aria-label={t("performance.securities")} className="card divide-y text-sm">
          {securities.map((of) => (
            <li key={of.security} className="space-y-1 px-4 py-2">
              <p className="font-medium">
                {of.security}
                {of.units !== null && (
                  <span className="text-content-muted"> · {t("holdings.units", { units: plain(of.units) })}</span>
                )}
              </p>
              <dl className="grid grid-cols-2 gap-x-3 sm:grid-cols-5">
                {FIGURES.map((field) => (
                  <div key={field}>
                    <dt className="text-xs text-content-muted">{t(`performance.${field}`)}</dt>
                    <dd className="tabular-nums">{amount(of[field])}</dd>
                  </div>
                ))}
              </dl>
            </li>
          ))}
        </ul>
      )}
      {securities.length > 0 && (
        <div className="grid gap-4 sm:grid-cols-2">
          <Shares
            title={t("performance.bySector")}
            unnamed={t("performance.noSector")}
            shares={report.by_sector}
            currency={currency}
          />
          <Shares
            title={t("performance.byRegion")}
            unnamed={t("performance.noRegion")}
            shares={report.by_geography}
            currency={currency}
          />
        </div>
      )}
    </div>
  );
}
