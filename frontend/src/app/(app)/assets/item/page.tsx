"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense } from "react";

import { AssetView } from "@/components/assets/AssetView";
import type { AssetAsked } from "@/lib/api/queries";

function Item() {
  const t = useTranslations("pages.assets");
  const said = useSearchParams();
  const symbol = said.get("symbol");
  const kind = said.get("kind");
  const name = said.get("name");
  const asked: AssetAsked | undefined = symbol
    ? { symbol }
    : kind && name
      ? { kind, name }
      : undefined;
  return (
    <div className="space-y-4">
      <Link href="/assets" className="text-sm text-accent hover:underline">
        {t("all")}
      </Link>
      {asked ? <AssetView asked={asked} /> : <p className="card p-8 text-center text-sm">{t("unknown")}</p>}
    </div>
  );
}

export default function ItemPage() {
  return (
    <Suspense>
      <Item />
    </Suspense>
  );
}
