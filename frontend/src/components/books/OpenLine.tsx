// The line of Home: how much is open, and what comes first.

import Link from "next/link";

import type { Point } from "@/lib/api/queries";

import { says } from "./ToConfirm";

export function OpenLine({ points }: { points: Point[] }) {
  const [first] = points;
  if (!first) return null;
  const count = points.length === 1 ? "1 point is open" : `${points.length} points are open`;
  return (
    <p role="note" aria-label="What is open" className="alert-warning break-words">
      <Link href="/to-confirm" className="font-semibold underline">
        {count}
      </Link>
      . First: {first.name}: {says(first)}
    </p>
  );
}
