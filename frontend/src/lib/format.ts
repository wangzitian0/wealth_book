// Money stays the decimal string of the server up to here. `Intl` formats the string itself, without a float.

function parts(amount: string, currency: string, signDisplay: "negative" | "exceptZero" = "negative") {
  // By its code, not its symbol: `$` reads as more than one currency.
  const options = { style: "currency", currency, currencyDisplay: "code", signDisplay } as const;
  return new Intl.NumberFormat("en-US", options).formatToParts(amount as Intl.StringNumericLiteral);
}

export function money(amount: string, currency: string): string {
  return parts(amount, currency)
    .map((part) => part.value)
    .join("");
}

/** A change: with its sign, up as well as down. */
export function signed(amount: string, currency: string): string {
  return parts(amount, currency, "exceptZero")
    .map((part) => part.value)
    .join("");
}

/** A share that the server gives in percent. */
export function percent(value: string): string {
  const options = { maximumFractionDigits: 0 } as const;
  return `${new Intl.NumberFormat("en-US", options).format(value as Intl.StringNumericLiteral)}%`;
}

/** The amount alone, where the currency is said beside it: a table has no room to repeat it. */
export function figure(amount: string, currency: string): string {
  return parts(amount, currency)
    .filter((part) => part.type !== "currency" && part.type !== "literal")
    .map((part) => part.value)
    .join("");
}

/** A number of units or a unit price of the server without the zeros that its scale adds: `10`, `1000.5`. */
export function plain(value: string): string {
  return value.includes(".") ? value.replace(/\.?0+$/, "") : value;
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
