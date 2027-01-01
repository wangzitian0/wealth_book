import { ChevronRight } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";

import { unsaidOf } from "@/components/classification/ToSort";
import { NAV, screenOf } from "@/components/navigation";
import { useRecords } from "@/lib/api/records";
import { useAssets, useExchangeRates, useFiles, usePayers } from "@/lib/api/queries";

const GROUPS = ["data", "outside", "settings"] as const;

/** The screens under More, in three groups: a page of its own on a narrow screen, beside its page on a wide one.
 * `account` stands at the end of the settings. */
export function MoreMenu({ current, account }: { current: string; account?: React.ReactNode }) {
  const t = useTranslations("app");
  const chosen = screenOf(current)?.href;
  // How much each page holds, as far as it is read.
  const files = useRecords("period", useFiles().data).data?.length;
  const assets = useAssets().data?.items.length;
  const rates = useExchangeRates().data?.items.length;
  const payers = unsaidOf(usePayers().data ?? []).length;
  const said: Partial<Record<string, string>> = {
    "/files": files === undefined ? undefined : t("count.files", { count: files }),
    "/assets": assets === undefined ? undefined : t("count.assets", { count: assets }),
    "/rates": rates === undefined ? undefined : t("count.rates", { count: rates }),
    "/classification": payers ? t("count.payers", { count: payers }) : undefined,
  };
  return (
    <nav aria-label={t("nav.more")} className="space-y-4">
      {GROUPS.map((group) => (
        <section key={group} aria-label={t(`moreGroups.${group}`)}>
          <h2 className="mb-1.5 px-1 text-[13px] font-semibold text-content-muted">{t(`moreGroups.${group}`)}</h2>
          <ul className="card divide-y overflow-hidden">
            {NAV.filter((of) => of.more === group && !of.unlisted)
              .map(({ href, label, icon: Icon }) => (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={href === chosen ? "page" : undefined}
                  // The count describes the link, and is no part of its name.
                  aria-describedby={said[href] ? `count${href}` : undefined}
                  className={`flex min-h-[52px] items-center gap-3 px-3.5 py-2 ${
                    href === chosen ? "bg-accent-muted text-accent" : "hover:bg-surface-muted"
                  }`}
                >
                  <Icon aria-hidden="true" className="h-5 w-5 shrink-0 text-accent" />
                  <span className="grow whitespace-nowrap">{t(`nav.${label}`)}</span>
                  {href === "/classification" && (
                    <span aria-hidden="true" className="min-w-0 truncate text-xs text-content-muted">
                      {t("classificationAbout")}
                    </span>
                  )}
                  {said[href] && (
                    <span id={`count${href}`} aria-hidden="true" className={href === "/classification" ? "badge-warning" : "shrink-0 text-xs text-content-muted"}>
                      {said[href]}
                    </span>
                  )}
                  <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-content-faint" />
                </Link>
              </li>
            ))}
          </ul>
          {group === "settings" && account}
        </section>
      ))}
    </nav>
  );
}
