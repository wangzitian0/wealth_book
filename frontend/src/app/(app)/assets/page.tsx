"use client";

// What a person has and owes beside the money of the accounts, by what kind of thing it is. Each one has a page with its
// records and prices. A value that no statement says is typed here.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { securityOf, securityPage, thingPage } from "@/components/assets/asset";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { ValueForm } from "@/components/values/ValueForm";
import { useBalanceSheet, useHoldings, useSaveValuation, useSettings, useValuations } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, plain } from "@/lib/format";
import { useNames } from "@/lib/names";
import { today } from "@/lib/period";

function Entry({ href, name, about, worth }: { href: string; name: string; about: string; worth: string }) {
  return (
    <li>
      <Link href={href} className="flex items-center justify-between gap-3 px-4 py-2 text-sm">
        <span className="min-w-0 break-words">
          <span className="font-medium">{name}</span>
          <span className="block text-xs text-content-muted">{about}</span>
        </span>
        <span className="shrink-0 tabular-nums">
          {worth} <span aria-hidden="true">›</span>
        </span>
      </Link>
    </li>
  );
}

// The things that a person added and that are no security: each is an account of its own.
const THINGS = ["property", "investment_property", "receivable", "other_asset"];

export default function AssetsPage() {
  const t = useTranslations("pages.assets");
  const values = useTranslations("wealth.values");
  const names = useNames();
  const dates = useDates();
  const holdings = useHoldings(today());
  const typed = useValuations();
  const settings = useSettings();
  const sheet = useBalanceSheet(today());
  const save = useSaveValuation();
  const error = holdings.error ?? typed.error ?? settings.error ?? sheet.error ?? save.error;

  // The newest value of each thing: the server lists the newest day first.
  const things = new Map<string, NonNullable<typeof typed.data>["items"][number]>();
  for (const of of typed.data?.items ?? []) {
    const key = JSON.stringify([of.kind, of.name]);
    if (!things.has(key)) things.set(key, of);
  }
  const kinds = (typed.data?.kinds ?? [])
    .map(({ kind }) => ({ kind, found: [...things.values()].filter((of) => of.kind === kind) }))
    .filter(({ found }) => found.length > 0);
  const securities = holdings.data?.holdings ?? [];
  const owned = (sheet.data?.assets ?? []).filter((of) => THINGS.includes(of.nature ?? "") && of.account_id);

  return (
    <div className="space-y-4">
      <PageHeader title={t("title")} description={t("description")} />
      {error && <ErrorAlert message={error.message} />}
      {holdings.data && typed.data && settings.data && sheet.data ? (
        <>
          {securities.length === 0 && kinds.length === 0 && owned.length === 0 && (
            <p className="card p-8 text-center text-sm text-content-muted">{t("none")}</p>
          )}
          {securities.length > 0 && (
            <section aria-label={t("securities")} className="card">
              <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("securities")}</h2>
              <ul className="divide-y">
                {securities.map((of) => (
                  <Entry
                    key={`${of.account_id} ${securityOf(of)}`}
                    href={securityPage(securityOf(of))}
                    name={[of.name, of.symbol].filter(Boolean).join(" · ")}
                    about={[
                      of.units && t("units", { units: plain(of.units) }),
                      of.price
                        ? t("price", { price: `${of.currency} ${plain(of.price)}`, day: dates.day(of.price_date) })
                        : t("noPrice"),
                      t(`source.${of.price_source === "list" ? "statement" : of.price_source === "typed" ? "typed" : "market"}`),
                      of.account,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                    worth={of.amount ? money(of.amount, holdings.data.currency) : "—"}
                  />
                ))}
              </ul>
            </section>
          )}
          {owned.length > 0 && (
            <section aria-label={t("owned")} className="card">
              <h2 className="border-b px-4 py-2 text-sm font-semibold">{t("owned")}</h2>
              <ul className="divide-y">
                {owned.map((of) => (
                  <Entry
                    key={`${of.account_id} ${of.source_currency}`}
                    href="/balance-sheet"
                    name={of.name}
                    about={of.source_currency}
                    worth={money(of.amount, sheet.data.currency)}
                  />
                ))}
              </ul>
            </section>
          )}
          {kinds.length > 0 && (
            <section aria-label={values("typed")} className="space-y-3">
              {kinds.map(({ kind, found }) => (
                <div key={kind} className="card">
                  <h2 className="border-b px-4 py-2 text-sm font-semibold">{names.kind(kind)}</h2>
                  <ul aria-label={names.kind(kind)} className="divide-y">
                    {found.map((of) => (
                      <Entry
                        key={of.id}
                        href={thingPage(of)}
                        name={of.name}
                        about={dates.day(of.day)}
                        worth={money(of.value, of.currency)}
                      />
                    ))}
                  </ul>
                </div>
              ))}
            </section>
          )}
          <Link href="/portfolio" className="block text-sm text-accent hover:underline">
            {t("recordTrade")} ›
          </Link>
          <ValueForm
            kinds={typed.data.kinds}
            base={settings.data.base_currency}
            disabled={save.isPending}
            onSave={(value, saved) => save.mutate(value, { onSuccess: saved })}
          />
        </>
      ) : (
        !error && <Loading label={t("loading")} />
      )}
    </div>
  );
}
