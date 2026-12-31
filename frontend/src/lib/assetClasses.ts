// The classes of net worth, and whether a thing can be had, in the words of the reader: under `words`.

import { useTranslations } from "next-intl";

export function useAssetWords() {
  const t = useTranslations("words");
  // A code that the pages do not know yet is shown as it is.
  const named = (kind: "assetClass" | "liquidity") => (code: string) => {
    const key = `${kind}.${code}` as Parameters<typeof t>[0];
    return t.has(key) ? t(key) : code;
  };
  return { assetClass: named("assetClass"), liquidity: named("liquidity") };
}
