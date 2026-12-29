// Money stays the decimal string of the server up to here. `Intl` formats the string itself, without a float.

function parts(amount: string, currency: string) {
  // By its code, not its symbol: `$` reads as more than one currency.
  const options = { style: "currency", currency, currencyDisplay: "code", signDisplay: "negative" } as const;
  return new Intl.NumberFormat("en-US", options).formatToParts(amount as Intl.StringNumericLiteral);
}

export function money(amount: string, currency: string): string {
  return parts(amount, currency)
    .map((part) => part.value)
    .join("");
}

/** The amount alone, where the currency is said beside it: a table has no room to repeat it. */
export function figure(amount: string, currency: string): string {
  return parts(amount, currency)
    .filter((part) => part.type !== "currency" && part.type !== "literal")
    .map((part) => part.value)
    .join("");
}

/** A day of the server, `2026-03-31`, as `Mar 31, 2026`. */
export function day(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-US", { year: "numeric", month: "short", day: "numeric" });
}

export function month(value: string): string {
  return new Date(`${value}T00:00:00`).toLocaleDateString("en-US", { year: "numeric", month: "short" });
}

export function moment(value: string): string {
  return new Date(value).toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
