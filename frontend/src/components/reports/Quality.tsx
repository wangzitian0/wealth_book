import Link from "next/link";
import { useTranslations } from "next-intl";

import { useSaid } from "@/lib/said";
import type { Quality as Report } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";

const BADGE = { A: "badge-success", B: "badge-success", C: "badge-warning", D: "badge-error" } as const;

/** How good the data is, and where to put right what takes points away. No report waits for it. */
export function Quality({ report, sheet, open }: { report: Report; sheet: string; open: number }) {
  const t = useTranslations("statements.quality");
  const { day } = useDates();
  const said = useSaid();
  const places: Record<Report["parts"][number]["part"], string> = {
    equation: sheet,
    balances: "/todo",
    categories: "/todo",
    files: "/files",
  };
  // A high grade is not the same as nothing open: a part, or the list of what is to confirm, can still hold something.
  const waits = open > 0 || report.parts.some((part) => part.open > 0);
  const says = t(`grades.${report.grade === "A" && waits ? "B" : report.grade}`);
  return (
    <div className="space-y-4">
      <p className="text-sm text-content-muted">{t("at", { day: day(report.as_of_date) })}</p>
      <div className="card flex flex-wrap items-center gap-3 p-4">
        <p data-testid="quality-score" className="text-3xl font-semibold tabular-nums">
          {report.score} <span className="text-sm font-normal text-content-muted">{t("outOf")}</span>
        </p>
        <span className={BADGE[report.grade]}>{t("grade", { grade: report.grade })}</span>
        <p className="w-full text-sm text-content-muted">{t("always", { says })}</p>
      </div>
      <ul aria-label={t("partsName")} className="card divide-y">
        {report.parts.map((each) => (
          <li key={each.part} className="space-y-1 px-4 py-3 text-sm">
            <p className="flex justify-between gap-3 font-semibold">
              <span>{t(`parts.${each.part}`)}</span>
              <span className="shrink-0 tabular-nums">
                {t("points", { points: String(each.points), of: String(each.of) })}
              </span>
            </p>
            <p className="break-words text-content-muted">{said(each.summary)}</p>
            {each.open > 0 && (
              <Link href={places[each.part]} className="text-accent hover:underline">
                {t(`actions.${each.part}`)}
              </Link>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
