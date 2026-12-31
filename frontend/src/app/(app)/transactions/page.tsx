"use client";

// The audit. A phone shows the list; on a wide screen the list is beside this page, which then shows the first of it.

import { Suspense } from "react";

import { AuditList, useListed } from "@/components/transactions/AuditList";
import { Chosen } from "@/components/transactions/chosen";
import { useWide } from "@/lib/wide";

import TransactionPage from "./[id]/page";

function First() {
  const first = useListed().listed[0]?.id;
  if (!first) return null; // the list says that there is none
  return (
    <Chosen.Provider key={first} value={first}>
      <TransactionPage />
    </Chosen.Provider>
  );
}

export default function AuditPage() {
  const wide = useWide();
  return <Suspense>{wide ? <First /> : <AuditList />}</Suspense>;
}
