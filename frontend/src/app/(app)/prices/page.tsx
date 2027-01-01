"use client";

// The price of each security that is held, with where it is from. Each opens its asset, where its closes are listed
// and a price is typed.

import { useTranslations } from "next-intl";

import { securityOf, securityPage } from "@/components/assets/asset";
import { Item } from "@/components/more/Item";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useHoldings } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { plain } from "@/lib/format";
import { today } from "@/lib/period";

export default function PricesPage() {
  const t = useTranslations("pages.prices");
  const dates = useDates();
  const held = useHoldings(today());
  // One security can stand in several accounts: it has one price.
  const securities = [...new Map((held.data?.holdings ?? []).map((of) => [securityOf(of), of])).values()].sort((a, b) =>
    securityOf(a).localeCompare(securityOf(b)),
  );
  return (
    <div className="space-y-3">
      <PageHeader title={t("title")} />
      {held.error && <ErrorAlert message={held.error.message} />}
      {!held.data ? (
        !held.error && <Loading label={t("loading")} />
      ) : securities.length === 0 ? (
        <p className="card p-8 text-center text-sm text-content-muted">{t("empty")}</p>
      ) : (
        <ul aria-label={t("title")} className="card card-list divide-y overflow-hidden">
          {securities.map((of) => (
            <li key={securityOf(of)}>
              <Item
                href={securityPage(securityOf(of))}
                title={of.name ?? securityOf(of)}
                sub={t("from", { day: dates.day(of.price_date), source: t(`source.${of.price_source}`) })}
                tag={of.stale && <span className="badge-warning">{t("old")}</span>}
                value={of.price === null ? t("none") : `${of.currency} ${plain(of.price)}`}
              />
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
