"use client";

// One asset: what it is worth, what records it and, of a security, its prices.

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { Security } from "@/components/assets/Security";
import { Thing } from "@/components/assets/Thing";
import { Loading } from "@/components/ui";

function Asset() {
  const t = useTranslations("pages.assets");
  const asked = useSearchParams();
  const symbol = asked.get("symbol");
  const [kind, name] = [asked.get("kind"), asked.get("name")];
  return (
    <div className="space-y-4">
      <Link href="/assets" className="text-sm text-accent hover:underline">
        {t("all")}
      </Link>
      {symbol ? (
        <Security symbol={symbol} />
      ) : kind && name ? (
        <Thing kind={kind} name={name} />
      ) : (
        <p className="card p-8 text-center text-sm text-content-muted">{t("unknown")}</p>
      )}
    </div>
  );
}

export default function AssetPage() {
  const t = useTranslations("pages.assets");
  return (
    <Suspense fallback={<Loading label={t("loading")} />}>
      <Asset />
    </Suspense>
  );
}
