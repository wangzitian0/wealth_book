// The reports of a period, frozen: they stay as they were made while the books change.

import Link from "next/link";
import { useTranslations } from "next-intl";

import type { Package, PackageDocument, PackageReadiness, PackageSummary } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";

import { Loading } from "../ui";
import { AnnualizedIncome } from "./AnnualizedIncome";
import { BalanceSheet } from "./BalanceSheet";
import { CashFlow } from "./CashFlow";
import { Holdings } from "./Holdings";
import { IncomeStatement } from "./IncomeStatement";
import { PackageNotes } from "./PackageNotes";
import { PackagePerformance } from "./PackagePerformance";
import { PackageStatus } from "./PackageStatus";
import { PackageTraceability } from "./PackageTraceability";

const EXPORTS = [
  ["csv", "CSV"],
  ["json", "JSON"],
  ["zip", "ZIP"],
] as const;

function usePeriod() {
  const t = useTranslations("statements.packages");
  const { fullDay } = useDates();
  return (of: PackageSummary) => t("period", { start: fullDay(of.start_date), end: fullDay(of.end_date) });
}

/** The reports of a package, frozen or looked at before that. */
function Sections({ document }: { document: PackageDocument }) {
  const { balance_sheet, income_statement, cash_flow, holdings, annualized_income, notes, traceability } = document;
  const performance = document.investment_performance;
  const t = useTranslations("statements.report");
  return (
    <>
      <h3 className="text-lg font-semibold">{t("balance_sheet")}</h3>
      <BalanceSheet report={balance_sheet} />
      <h3 className="text-lg font-semibold">{t("income_statement")}</h3>
      <IncomeStatement report={income_statement} />
      <h3 className="text-lg font-semibold">{t("cash_flow")}</h3>
      <CashFlow report={cash_flow} />
      <h3 className="text-lg font-semibold">{t("holdings")}</h3>
      <Holdings report={holdings} />
      {performance && (
        <>
          <h3 className="text-lg font-semibold">{t("investment_performance")}</h3>
          <PackagePerformance report={performance} />
        </>
      )}
      {annualized_income && (
        <>
          <h3 className="text-lg font-semibold">{t("annualized_income")}</h3>
          <AnnualizedIncome report={annualized_income} />
        </>
      )}
      {notes && (
        <>
          <h3 className="text-lg font-semibold">{t("notes")}</h3>
          <PackageNotes notes={notes} />
        </>
      )}
      {traceability && (
        <>
          <h3 className="text-lg font-semibold">{t("traceability")}</h3>
          <PackageTraceability appendix={traceability} />
        </>
      )}
    </>
  );
}

function Frozen({ of }: { of: Package }) {
  const { quality, readiness, open_points } = of.document;
  const t = useTranslations("statements.packages");
  const { moment } = useDates();
  const period = usePeriod();
  return (
    <article aria-label={t("frozenName")} className="space-y-4">
      <div className="card space-y-2 p-4">
        <h2 className="font-semibold">{period(of)}</h2>
        <p className="text-sm text-content-muted">
          {t("frozen", {
            moment: moment(of.created_at),
            currency: of.currency,
            score: String(quality.score),
            grade: quality.grade,
          })}
        </p>
        <p className="flex flex-wrap gap-2 print:hidden">
          {EXPORTS.map(([format, label]) => (
            <a key={format} href={`/api/reports/packages/${of.id}/export?format=${format}`} download className="btn-secondary">
              {t("download", { format: label })}
            </a>
          ))}
          {/* The browser prints the package alone, and saves it as PDF where the person chooses that. */}
          <button type="button" onClick={() => window.print()} className="btn-secondary">
            {t("print")}
          </button>
        </p>
      </div>
      {readiness && <PackageStatus readiness={readiness} points={open_points} />}
      <Sections document={of.document} />
    </article>
  );
}

/** What a package of the period would hold now. Its readiness and open points stand above, so they are not repeated. */
function Preview({ start, end, document }: { start: string; end: string; document: PackageDocument }) {
  const { quality, balance_sheet } = document;
  const t = useTranslations("statements.packages");
  const { fullDay } = useDates();
  return (
    <article aria-label={t("previewName")} className="space-y-4">
      <div className="card space-y-2 p-4">
        <h2 className="font-semibold">
          {t("notFrozen", { start: fullDay(start), end: fullDay(end) })}
        </h2>
        <p className="text-sm text-content-muted">
          {t("asNow", { currency: balance_sheet.currency, score: String(quality.score), grade: quality.grade })}
        </p>
      </div>
      <Sections document={document} />
    </article>
  );
}

interface Props {
  /** The period that is chosen above: a new package is of it. */
  start: string;
  end: string;
  packages?: PackageSummary[];
  chosen?: Package;
  /** Whether the package of the period above is looked at, and what it holds once that is there. */
  previewing: boolean;
  preview?: PackageDocument;
  previewAddress: string;
  freezing: boolean;
  /** Of a package of the period above, if it were made now. */
  status?: PackageReadiness;
  address: (id: string) => string;
  onFreeze: () => void;
}

export function Packages(props: Props) {
  const { start, end, packages, chosen, freezing, status, address, onFreeze } = props;
  const { previewing, preview, previewAddress } = props;
  const t = useTranslations("statements.packages");
  const { fullDay, moment } = useDates();
  const period = usePeriod();
  return (
    <div className="space-y-4">
      <div className="card flex flex-wrap items-center justify-between gap-3 p-4 print:hidden">
        <p className="text-sm text-content-muted">{t("about")}</p>
        <div className="flex flex-wrap items-center gap-2">
          <Link href={previewAddress} aria-current={previewing ? "true" : undefined} className="btn-secondary">
            {t("preview")}
          </Link>
          <button type="button" onClick={onFreeze} disabled={freezing} className="btn-secondary">
            {freezing ? t("freezing") : t("freeze", { start: fullDay(start), end: fullDay(end) })}
          </button>
        </div>
      </div>
      {status && (
        <div className="print:hidden">
          <PackageStatus readiness={status.readiness} points={status.open_points} />
        </div>
      )}
      {!packages && <Loading label={t("loading")} />}
      {packages?.length === 0 && <p className="text-sm text-content-muted">{t("none")}</p>}
      {packages !== undefined && packages.length > 0 && (
        <ul aria-label={t("name")} className="card divide-y print:hidden">
          {packages.map((each) => (
            <li key={each.id}>
              <Link
                href={address(each.id)}
                aria-current={chosen?.id === each.id ? "true" : undefined}
                className="flex flex-wrap justify-between gap-2 px-4 py-2 text-sm hover:bg-surface-muted aria-[current]:bg-accent-muted"
              >
                <span className="font-medium">{period(each)}</span>
                <span className="text-content-muted">{t("frozenAt", { moment: moment(each.created_at) })}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
      {previewing && !preview && <Loading label={t("loadingPreview")} />}
      {previewing && preview && <Preview start={start} end={end} document={preview} />}
      {chosen && <Frozen of={chosen} />}
    </div>
  );
}
