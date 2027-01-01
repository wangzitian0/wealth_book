"use client";

// On the page of a transaction that was just recorded: that it is, and the way to record another.

import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useState } from "react";

import { AddSheet } from "./AddSheet";

function Banner() {
  const t = useTranslations("pages.record");
  const asked = useSearchParams().has("recorded");
  const [again, setAgain] = useState(false);
  if (!asked) return null;
  return (
    <div role="status" className="card flex items-center justify-between gap-3 px-3.5 py-2 text-sm">
      <span className="font-medium">{t("saved")}</span>
      <button type="button" className="btn-secondary shrink-0 py-1 text-sm" onClick={() => setAgain(true)}>
        {t("another")}
      </button>
      {again && <AddSheet initial="record" onClose={() => setAgain(false)} />}
    </div>
  );
}

export function Recorded() {
  return (
    <Suspense>
      <Banner />
    </Suspense>
  );
}
