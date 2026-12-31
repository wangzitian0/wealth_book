import Link from "next/link";
import { useTranslations } from "next-intl";

import { NAV } from "@/components/navigation";
import { PageHeader } from "@/components/ui";

/** The screens that the bar of a phone has no room for. */
export default function MorePage() {
  const t = useTranslations("app.nav");
  return (
    <div className="space-y-4">
      <PageHeader title={t("more")} />
      <ul className="card divide-y">
        {NAV.filter((of) => !of.tab).map(({ href, label }) => (
          <li key={href}>
            <Link href={href} className="flex justify-between gap-3 px-4 py-3 text-sm font-medium">
              {t(label)}
              <span aria-hidden="true" className="text-content-muted">
                ›
              </span>
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
