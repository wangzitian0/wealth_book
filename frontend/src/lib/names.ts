// The server says these in codes: the words of the reader are in `i18n/messages`, under `words`.

import { useTranslations } from "next-intl";

import en from "@/i18n/messages/en/words";

// The server names a preset label in English until a person renames it.
const PRESET = new Map(Object.entries(en.label).map(([key, name]) => [name, key]));

export function useNames() {
  const t = useTranslations("words");
  // A code that the pages do not know yet is shown as it is.
  const named = (kind: "category" | "how" | "aspect" | "waiting" | "kind" | "label") => (code: string) => {
    const key = `${kind}.${code || "none"}` as Parameters<typeof t>[0];
    return t.has(key) ? t(key) : code;
  };
  const label = (name: string) => (PRESET.has(name) ? named("label")(PRESET.get(name)!) : name);
  // The server names an account that no file names, and the accounts that the books open themselves, in English.
  const account = (name: string) => {
    if (name === "Money in transit") return t("account.transit");
    if (name === "Opening balances") return t("account.opening");
    const held = /^(.*) holdings$/.exec(name);
    const said = held ? t("account.holdings", { name: held[1] }) : name;
    return said.replace(/Unnamed (account|card)/g, (_, kind: "account" | "card") => t(`account.unnamed.${kind}`));
  };
  return {
    account,
    // The names of the labels down to one, with the currency that a line is told apart by: `Living › Dining (USD)`.
    path: (description: string) => {
      const [, names, currency = ""] = /^(.*?)( \([A-Z]{3}\))?$/.exec(description)!;
      return names.split(" › ").map(label).join(" › ") + currency;
    },
    category: named("category"),
    how: named("how"),
    aspect: named("aspect"),
    waiting: named("waiting"),
    kind: named("kind"),
    label,
  };
}
