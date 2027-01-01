// Whether a package is ready, what contradicts itself and what is open. Nothing here keeps one from being made.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { useSaid } from "@/lib/said";
import type { Package } from "@/lib/api/queries";

type Readiness = NonNullable<Package["document"]["readiness"]>;
type OpenPoint = Package["document"]["open_points"][number];

const BADGE = { ready: "badge-success", draft: "badge-muted", blocked: "badge-error" } as const;

/** How many open points are listed before the rest are left to the page of what is to confirm. */
const FIRST = 10;

/** Where a person acts on a point. */
const PAGE: Record<OpenPoint["kind"], string> = {
  file: "/files",
  currency: "/files",
  which_account: "/files",
  difference: "/todo",
  payer: "/todo",
  receipt: "/todo",
  account: "/accounts",
  holding: "/portfolio",
  note: "/todo",
  same: "/todo",
  omitted: "/todo",
  filing: "/todo",
};

export function PackageStatus({ readiness, points }: { readiness: Readiness; points: OpenPoint[] }) {
  const t = useTranslations("statements.readiness");
  const said = useSaid();
  const sentence = readiness.state === "ready" ? t("open", { count: points.length }) : t(readiness.state);
  return (
    <section aria-label={t("name")} className="card space-y-2 p-4 text-sm">
      <p className="flex flex-wrap items-center gap-2">
        <span className={BADGE[readiness.state]}>{t(`state.${readiness.state}`)}</span>
        {sentence}
      </p>
      {readiness.blockers.map((each) => (
        <p key={each.code}>
          <span className="font-medium">{said(each.label)}.</span> {said(each.reason)}
        </p>
      ))}
      {points.length > 0 && (
        <ul aria-label={t("points")} className="divide-y">
          {points.slice(0, FIRST).map((point, index) => (
            <li key={`${index} ${point.says}`}>
              <Link href={PAGE[point.kind]} className="block break-words py-1.5 hover:underline">
                {said(point.says)}
              </Link>
            </li>
          ))}
        </ul>
      )}
      {points.length > FIRST && (
        <Link href="/todo" className="text-accent hover:underline">
          {t("more", { count: points.length - FIRST })}
        </Link>
      )}
    </section>
  );
}
