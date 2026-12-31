// Beside net worth: how many trades that were noted by hand no payment has matched yet.

import Link from "next/link";
import { useTranslations } from "next-intl";

export function ToReconcile({ count }: { count: number }) {
  const t = useTranslations("statements.check");
  if (count === 0) return null;
  return (
    <p className="text-xs">
      <Link href="/portfolio" className="badge-warning">
        {t("toReconcile", { count })}
      </Link>
    </p>
  );
}
