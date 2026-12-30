import Link from "next/link";

import type { Quality as Report } from "@/lib/api/queries";
import { day } from "@/lib/format";

const GRADES: Record<Report["grade"], [badge: string, says: string]> = {
  A: ["badge-success", "Everything was checked and nothing is open."],
  B: ["badge-success", "The books are good, with something open."],
  C: ["badge-warning", "Some of this needs your attention."],
  D: ["badge-error", "Much of this is missing or open."],
};

const PARTS: Record<Report["parts"][number]["part"], string> = {
  equation: "The balance sheet adds up",
  balances: "Balances are explained",
  categories: "Money has a category",
  files: "Files are in the books",
};

/** How good the data is, and where to put right what takes points away. No report waits for it. */
export function Quality({ report, sheet, open }: { report: Report; sheet: string; open: number }) {
  const places: Record<Report["parts"][number]["part"], [string, string]> = {
    equation: [sheet, "Open the balance sheet"],
    balances: ["/to-confirm", "See what is to confirm"],
    categories: ["/to-confirm", "Say what the money was"],
    files: ["/files", "Open the files"],
  };
  const [badge, ofGrade] = GRADES[report.grade];
  // A high grade is not the same as nothing open: a part, or the list of what is to confirm, can still hold something.
  const waits = open > 0 || report.parts.some((part) => part.open > 0);
  const says = report.grade === "A" && waits ? GRADES.B[1] : ofGrade;
  return (
    <div className="space-y-4">
      <p className="text-sm text-content-muted">At the end of {day(report.as_of_date)}</p>
      <div className="card flex flex-wrap items-center gap-3 p-4">
        <p data-testid="quality-score" className="text-3xl font-semibold tabular-nums">
          {report.score} <span className="text-sm font-normal text-content-muted">of 100</span>
        </p>
        <span className={badge}>Grade {report.grade}</span>
        <p className="w-full text-sm text-content-muted">{says} Every report is there whatever the score is.</p>
      </div>
      <ul aria-label="Parts of the score" className="card divide-y">
        {report.parts.map((each) => (
          <li key={each.part} className="space-y-1 px-4 py-3 text-sm">
            <p className="flex justify-between gap-3 font-semibold">
              <span>{PARTS[each.part]}</span>
              <span className="shrink-0 tabular-nums">
                {each.points} of {each.of}
              </span>
            </p>
            <p className="break-words text-content-muted">{each.summary}</p>
            {each.open > 0 && (
              <Link href={places[each.part][0]} className="text-accent hover:underline">
                {places[each.part][1]}
              </Link>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
}
