"use client";

// The period of the header of home, the audit and the statements: one picker, and what it chooses carries from each of
// these pages to the next.

import { PeriodStepper } from "@/components/reports/PeriodStepper";
import { useSpan } from "@/components/statements/Frame";
import { useAuditSpan } from "@/components/transactions/AuditList";
import { isReport } from "@/lib/trail";

const PAGES = ["/", "/transactions"];

export const hasPeriod = (path: string) => PAGES.includes(path) || isReport(path);

function OfAudit() {
  const { span, go, held, all } = useAuditSpan();
  return <PeriodStepper span={span} onChange={go} held={held} all={all} />;
}

function OfReport({ path }: { path: string }) {
  const { span, go, held } = useSpan(path);
  return <PeriodStepper span={span} onChange={go} held={held} />;
}

export function PeriodBar({ path }: { path: string }) {
  return path === "/transactions" ? <OfAudit /> : <OfReport path={path} />;
}
