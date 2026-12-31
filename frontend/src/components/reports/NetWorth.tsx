import { useTranslations } from "next-intl";

import type { NetWorth as Report } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { figure } from "@/lib/format";

import { Chart } from "./Chart";
import { Warnings } from "./Section";

/** Net assets over the period, and beside them what is left without the restricted, where that is another figure. */
export function NetWorth({ report }: { report: Report }) {
  const { points, currency, fx_warnings } = report;
  const t = useTranslations("statements");
  const { day } = useDates();
  const series = [{ name: t("netWorth"), values: points.map((each) => each.net_assets) }];
  if (points.some((each) => each.net_assets !== each.net_assets_without_restricted)) {
    series.push({ name: t("worth.withoutRestricted"), values: points.map((each) => each.net_assets_without_restricted) });
  }
  return (
    <section aria-label={t("worth.name")} className="card p-4">
      <h2 className="mb-3 text-sm font-semibold">{t("worth.name")}</h2>
      <Warnings messages={fx_warnings.map((each) => each.message)} />
      {points.length < 2 ? (
        <p className="text-sm text-content-muted">{t("worth.tooShort")}</p>
      ) : (
        <>
          <Chart kind="line" currency={currency} labels={points.map((each) => day(each.as_of_date))} series={series} />
          <details className="mt-2 text-xs">
            <summary className="cursor-pointer text-content-muted">{t("worth.figures")}</summary>
            <table className="w-full text-right tabular-nums">
              <thead className="text-content-muted">
                <tr>
                  <th className="py-1 text-left font-medium">{t("worth.date")}</th>
                  {series.map((each) => (
                    <th key={each.name} className="py-1 font-medium">
                      {each.name}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {points.map((point, place) => (
                  <tr key={point.as_of_date} className="border-t">
                    <th className="py-1 text-left font-normal">{day(point.as_of_date)}</th>
                    {series.map((each) => (
                      <td key={each.name} className="py-1">
                        {figure(each.values[place]!, currency)}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        </>
      )}
    </section>
  );
}
