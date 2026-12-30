// Whether a package is ready, what contradicts itself and what is open. Nothing here keeps one from being made.

import Link from "next/link";

import type { Package } from "@/lib/api/queries";

type Readiness = NonNullable<Package["document"]["readiness"]>;
type OpenPoint = Package["document"]["open_points"][number];

const BADGE = { ready: "badge-success", draft: "badge-muted", blocked: "badge-error" } as const;
const LABEL = { ready: "Ready", draft: "Draft", blocked: "Blocked" } as const;

/** How many open points are listed before the rest are left to the page of what is to confirm. */
const FIRST = 10;

function sentence(state: Readiness["state"], open: number): string {
  if (state === "blocked") return "Some figures contradict each other or lack a rate, so do not rely on them.";
  if (state === "draft") return "There is nothing to report on yet.";
  if (open === 0) return "Nothing is open.";
  return open === 1 ? "1 point is open." : `${open} points are open.`;
}

/** Where a person acts on a point. */
const PAGE: Record<OpenPoint["kind"], string> = {
  file: "/files",
  currency: "/files",
  which_account: "/files",
  difference: "/to-confirm",
  payer: "/to-confirm",
  receipt: "/to-confirm",
  account: "/accounts",
  holding: "/portfolio",
  note: "/to-confirm",
};

export function PackageStatus({ readiness, points }: { readiness: Readiness; points: OpenPoint[] }) {
  return (
    <section aria-label="Readiness" className="card space-y-2 p-4 text-sm">
      <p className="flex flex-wrap items-center gap-2">
        <span className={BADGE[readiness.state]}>{LABEL[readiness.state]}</span>
        {sentence(readiness.state, points.length)}
      </p>
      {readiness.blockers.map((each) => (
        <p key={each.code}>
          <span className="font-medium">{each.label}.</span> {each.reason}
        </p>
      ))}
      {points.length > 0 && (
        <ul aria-label="Open points" className="divide-y">
          {points.slice(0, FIRST).map((point, index) => (
            <li key={`${index} ${point.says}`}>
              <Link href={PAGE[point.kind]} className="block break-words py-1.5 hover:underline">
                {point.says}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {points.length > FIRST && (
        <Link href="/to-confirm" className="text-accent hover:underline">
          And {points.length - FIRST} more
        </Link>
      )}
    </section>
  );
}
