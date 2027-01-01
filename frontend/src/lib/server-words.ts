// What the server writes itself is English. The pages say its fixed sentences and names in the reader's words, by the
// patterns here; anything else, which a file or a person wrote, stays as it is.

import { useLocale, useTranslations } from "next-intl";

import type { Locale } from "@/i18n/locale";
import en from "@/i18n/messages/en/words";
import { dayText } from "@/lib/dates";
import { iso } from "@/lib/period";

type Key = keyof typeof en.server;

const escaped = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

// A template of the English messages is what the server writes: `{name}` stands for what differs.
const PATTERNS = (Object.entries(en.server) as [Key, string][]).map(([key, template]) => {
  const names = [...template.matchAll(/\{(\w+)\}/g)].map((of) => of[1]);
  const source = template.split(/\{\w+\}/).map(escaped).join("(.+?)");
  return { key, names, pattern: new RegExp(`^${source}$`), fixed: template.replace(/\{\w+\}/g, "").length };
});
// The more of a sentence is fixed, the surer it is that sentence.
PATTERNS.sort((a, b) => b.fixed - a.fixed);

const NAMED = new Map(Object.entries(en.named).map(([key, name]) => [name, key as keyof typeof en.named]));

// A thing that a person typed a value of is named with its kind: `Harbour flat (property)`.
const KINDS = new Map(Object.entries(en.kind).map(([key, name]) => [name.toLowerCase(), key as keyof typeof en.kind]));

// A day as the server writes it in a sentence: `Mar 31, 2026` or `2026-03-31`.
const DAY = /^([A-Z][a-z]{2} \d{1,2}, \d{4}|\d{4}-\d{2}-\d{2})$/;

export function useServerWords() {
  const t = useTranslations("words");
  const locale = useLocale() as Locale;
  // A name that the books give an account or a source themselves.
  const named = (name: string): string => {
    // Where an account keeps several currencies, its name says which one: `Money in transit (SGD)`.
    const [, plain, currency = ""] = /^(.*?)( \([A-Z]{3}\))?$/.exec(name) ?? [name, name];
    const key = NAMED.get(plain);
    if (key) return t(`named.${key}`) + currency;
    const held = /^(.*) holdings( \([A-Z]{3}\))?$/.exec(name);
    if (held) return t("account.holdings", { name: named(held[1]) }) + (held[2] ?? "");
    const typed = /^(.*) \(([a-z ]+)\)( \([A-Z]{3}\))?$/.exec(name);
    const kind = typed && KINDS.get(typed[2]);
    if (kind) return t("account.thing", { name: typed[1], kind: t(`kind.${kind}`).toLowerCase() }) + (typed[3] ?? "");
    return name.replace(/Unnamed (account|card)/g, (_, kind: "account" | "card") => t(`account.unnamed.${kind}`));
  };
  const said = (text: string): string => {
    if (DAY.test(text)) return dayText(text.includes("-") ? text : iso(new Date(text)), locale);
    for (const { key, names, pattern } of PATTERNS) {
      const found = pattern.exec(text);
      if (!found) continue;
      // What a sentence holds can be a sentence or a name of the server too.
      const values = Object.fromEntries(names.map((name, at) => [name, said(found[at + 1])]));
      return t(`server.${key}`, values);
    }
    return named(text);
  };
  return { named, said };
}

/** Whether the reader can read the words that a model wrote: a Chinese page shows no reason that is written in none. */
export function useReads() {
  const locale = useLocale();
  return (words: string) => locale !== "zh" || /\p{Script=Han}/u.test(words);
}

/** The words of the server for an asset that a person typed, `Bought 5 ACME`. Any other line of a file or a person
 * stays as it is. */
export function useMemoWords() {
  const t = useTranslations("words.typed");
  return (memo: string) => {
    const found = /^(Added|Bought|Sold) (\d[\d.]*) (.+)$/.exec(memo);
    if (!found) return memo;
    const [, verb, units, name] = found;
    return t(verb as "Added" | "Bought" | "Sold", { units, name });
  };
}
