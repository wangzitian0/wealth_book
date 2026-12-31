import Link from "next/link";
import { useTranslations } from "next-intl";

import { NAV, screenOf } from "@/components/navigation";

/** The screens under More, in their two groups: a page of its own on a narrow screen, beside its page on a wide one. */
export function MoreMenu({ current }: { current: string }) {
  const t = useTranslations("app");
  const chosen = screenOf(current)?.href;
  return (
    <nav aria-label={t("nav.more")} className="space-y-4">
      {(["data", "settings"] as const).map((group) => (
        <section key={group} aria-label={t(`moreGroups.${group}`)}>
          <h2 className="mb-1.5 px-1 text-[13px] font-semibold text-content-muted">{t(`moreGroups.${group}`)}</h2>
          <ul className="card divide-y overflow-hidden">
            {NAV.filter((of) => of.more === group).map(({ href, label, icon: Icon }) => (
              <li key={href}>
                <Link
                  href={href}
                  aria-current={href === chosen ? "page" : undefined}
                  className={`flex min-h-[52px] items-center gap-3 px-3.5 py-2 ${
                    href === chosen ? "bg-accent-muted text-accent" : "hover:bg-surface-muted"
                  }`}
                >
                  <Icon aria-hidden="true" className="h-5 w-5 shrink-0 text-accent" />
                  <span className="min-w-0 grow break-words">{t(`nav.${label}`)}</span>
                  <span aria-hidden="true" className="text-lg text-content-faint">
                    ›
                  </span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </nav>
  );
}
