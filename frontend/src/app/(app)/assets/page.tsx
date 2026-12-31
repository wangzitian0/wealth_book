"use client";

// What a person has and owes beside the money of their accounts, by what kind of thing it is, each once. Each one has a
// page with its records and prices. The server says what each is worth.

import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { AddAsset } from "@/components/assets/AddAsset";
import { MONEY_KINDS, pageOf } from "@/components/assets/asset";
import { useKindName } from "@/components/assets/AssetView";
import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type AssetRow, useAssets } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, plain } from "@/lib/format";

function Entry({ of, base }: { of: AssetRow; base: string }) {
  const t = useTranslations("pages.assets");
  const dates = useDates();
  const own = of.native_amount !== null && of.source_currency !== base;
  const about =
    of.units !== null && of.price !== null
      ? t("unitsAt", {
          units: plain(of.units),
          price: `${of.source_currency} ${plain(of.price)}`,
          day: dates.day(of.price_day!),
        })
      : MONEY_KINDS.includes(of.kind)
        ? t(of.kind === "money_lent" ? "outstanding" : "principal")
        : of.price_day && dates.day(of.price_day);
  const source = [
    of.owed && t("owed"),
    of.price_source && t(`source.${of.price_source}`),
    of.let !== null && t(of.let ? "use.let" : "use.own"),
  ];
  return (
    <li>
      <Link href={pageOf(of)} className="flex min-h-[54px] items-center justify-between gap-2.5 px-3.5 py-2 text-sm">
        <span className="min-w-0 break-words">
          <span>
            {[of.name, of.symbol !== of.name && of.symbol].filter(Boolean).join(" · ")}
          </span>
          {about && <span className="block text-xs text-content-muted">{about}</span>}
          <span className="block text-xs text-content-muted">{source.filter(Boolean).join(" · ")}</span>
        </span>
        <span className="flex shrink-0 items-center gap-2">
          <span className="text-right tabular-nums">
            <span className="block font-medium">
              {own ? money(of.native_amount!, of.source_currency) : of.amount === null ? "—" : money(of.amount, base)}
            </span>
            {own && of.amount !== null && (
              <span className="block text-xs text-content-muted">{money(of.amount, base)}</span>
            )}
          </span>
          <ChevronRight aria-hidden="true" className="h-4 w-4 text-content-faint" />
        </span>
      </Link>
    </li>
  );
}

export default function AssetsPage() {
  const t = useTranslations("pages.assets");
  const kindName = useKindName();
  const assets = useAssets();
  const [adding, setAdding] = useState(false);
  const items = assets.data?.items ?? [];
  // Securities by what they are, the rest by kind. The server lists them in that order.
  const groupOf = (of: AssetRow) => (of.symbol ? of.group : of.kind);
  const groups = [...new Set(items.map(groupOf))];
  const title = (group: string) =>
    group === "stocks" || group === "funds" ? t(`groups.${group}`) : kindName(group);

  return (
    <div className="space-y-3">
      <PageHeader title={t("title")} />
      <button type="button" className="btn-primary w-full py-2.5" onClick={() => setAdding(true)}>
        ＋ {t("add")}
      </button>
      {assets.error && <ErrorAlert message={assets.error.message} />}
      {assets.data ? (
        <>
          {items.length === 0 && <p className="card p-8 text-center text-sm text-content-muted">{t("none")}</p>}
          {groups.map((group) => (
            <section key={group} aria-label={title(group)} className="space-y-1">
              <h2 className="mx-1 text-[13px] font-semibold text-content-muted">{title(group)}</h2>
              <ul className="card divide-y">
                {items
                  .filter((of) => groupOf(of) === group)
                  .map((of) => (
                    <Entry key={`${pageOf(of)} ${of.source_currency}`} of={of} base={assets.data.currency} />
                  ))}
              </ul>
            </section>
          ))}
          <p className="text-xs text-content-muted">
            {t.rich("foreignMoney", {
              link: (words) => (
                <Link href="/accounts" className="text-accent hover:underline">
                  {words}
                </Link>
              ),
            })}
          </p>
          <Link href="/portfolio" className="flex min-h-11 items-center text-sm text-accent hover:underline">
            {t("portfolio")} ›
          </Link>
        </>
      ) : (
        !assets.error && <Loading label={t("loading")} />
      )}
      {adding && (
        <Sheet title={t("add")} onClose={() => setAdding(false)}>
          <AddAsset onLeave={() => setAdding(false)} />
        </Sheet>
      )}
    </div>
  );
}
