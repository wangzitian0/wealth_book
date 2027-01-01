import Link from "next/link";
import { useTranslations } from "next-intl";

/** An address that no page answers to, said in the reader's language. */
export default function NotFound() {
  const t = useTranslations("app");
  return (
    <main className="flex min-h-screen flex-col items-center justify-center gap-3 p-6 text-center">
      <p className="text-sm text-content-muted">{t("notFound")}</p>
      <Link href="/" className="btn-secondary">
        {t("toHome")}
      </Link>
    </main>
  );
}
