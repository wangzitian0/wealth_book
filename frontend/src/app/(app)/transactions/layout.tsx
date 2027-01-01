"use client";

// On a wide screen the audit stands beside the transaction that is open. A phone shows one of the two.

import { useParams, usePathname } from "next/navigation";
import { Suspense } from "react";

import { AuditList } from "@/components/transactions/AuditList";
import { isStep, useTrail } from "@/lib/trail";
import { useWide } from "@/lib/wide";

export default function TransactionsLayout({ children }: { children: React.ReactNode }) {
  const screen = useWide();
  const { id } = useParams<{ id?: string }>();
  // One reached from a report stands in the columns of that way, not beside the audit.
  const trail = useTrail();
  const path = usePathname();
  const wide = screen && !(id && isStep(path, trail.paths));
  return (
    <div className={wide ? "grid grid-cols-[minmax(0,20rem)_minmax(0,1fr)] items-start gap-5" : undefined}>
      {wide && (
        <div>
          <Suspense>
            <AuditList current={id} beside />
          </Suspense>
        </div>
      )}
      {/* It stays in sight while the list beside it is read. */}
      <div className={wide ? "sticky top-4 max-h-[calc(100dvh-2rem)] overflow-y-auto" : undefined}>{children}</div>
    </div>
  );
}
