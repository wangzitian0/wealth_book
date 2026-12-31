"use client";

// On a wide screen the audit stands beside the transaction that is open. A phone shows one of the two.

import { useParams } from "next/navigation";
import { Suspense } from "react";

import { AuditList } from "@/components/transactions/AuditList";
import { useWide } from "@/lib/wide";

export default function TransactionsLayout({ children }: { children: React.ReactNode }) {
  const wide = useWide();
  const { id } = useParams<{ id?: string }>();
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
