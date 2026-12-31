// What is one asset: a security is told by its symbol, else by its name; any other thing by its kind and its name.

import type { AssetRow, Valuation } from "@/lib/api/queries";

export const securityOf = (of: { symbol: string | null; name: string | null }) => of.symbol ?? of.name ?? "";

export const securityPage = (symbol: string) => `/assets/item?${new URLSearchParams({ symbol })}`;

export const thingPage = (of: { kind: string; name: string }) =>
  `/assets/item?${new URLSearchParams({ kind: of.kind, name: of.name })}`;

export const pageOf = (of: AssetRow) => (of.symbol ? securityPage(of.symbol) : thingPage(of));

/** Of these the amount is all there is: no units and no price, and money goes in and comes back. */
export const MONEY_KINDS = ["wealth_product", "money_lent"];

/** The kinds that a person can add by hand. Any other kind is that of a typed value, which has a name of its own. */
const ADDED = ["stock", "fund", "property", "car", "gold", "wealth_product", "money_lent", "other"] as const;

export const addedKind = (kind: string) => ADDED.find((of) => of === kind);

/** The kind of the values that are typed of a thing. */
export function valueKind(of: AssetRow): Valuation["kind"] {
  if (of.let !== null) return of.let ? "let_property_value" : "property_value";
  return addedKind(of.kind) ? "other_asset" : (of.kind as Valuation["kind"]);
}
