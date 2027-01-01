// Money stays the decimal string of the server up to here. `Intl` formats the string itself, without a float.

// Chinese pages write a currency by its symbol and a minus as `−`; English pages keep the code, since `$` reads as more
// than one currency.
const SYMBOLS: Record<string, string> = {
  CNY: "¥",
  USD: "US$",
  SGD: "S$",
  HKD: "HK$",
  EUR: "€",
  GBP: "£",
  JPY: "JP¥",
};

const chinese = () => typeof document !== "undefined" && document.documentElement.lang.startsWith("zh");

function parts(amount: string, currency: string, signDisplay: "negative" | "exceptZero" = "negative", whole = false) {
  const options = { style: "currency", currency, currencyDisplay: "code", signDisplay } as const;
  const digits = whole ? { minimumFractionDigits: 0, maximumFractionDigits: 0 } : {};
  return new Intl.NumberFormat("en-US", { ...options, ...digits }).formatToParts(amount as Intl.StringNumericLiteral);
}

function written(amount: string, currency: string, signDisplay: "negative" | "exceptZero", whole = false): string {
  const of = parts(amount, currency, signDisplay, whole);
  const symbol = SYMBOLS[currency];
  if (!chinese() || symbol === undefined) return of.map((part) => part.value).join("");
  return of
    .map(({ type, value }) => {
      if (type === "currency") return symbol;
      if (type === "literal") return "";
      return type === "minusSign" ? "−" : value;
    })
    .join("");
}

export function money(amount: string, currency: string): string {
  return written(amount, currency, "negative");
}

/** A change: with its sign, up as well as down. */
export function signed(amount: string, currency: string): string {
  return written(amount, currency, "exceptZero");
}

/** An amount of a summary: a Chinese page leaves the cents to the pages of the detail. */
export function summary(amount: string, currency: string): string {
  return written(amount, currency, "negative", chinese());
}

/** A change in a summary. */
export function signedSummary(amount: string, currency: string): string {
  return written(amount, currency, "exceptZero", chinese());
}

/** An amount on the axis of a chart: short, with its currency. */
export function tick(value: number, currency: string): string {
  if (value === 0) return "0";
  const locale = chinese() ? "zh-CN" : "en-US";
  const said = new Intl.NumberFormat(locale, { notation: "compact", maximumFractionDigits: 2 }).format(Math.abs(value));
  const symbol = SYMBOLS[currency];
  if (chinese() && symbol !== undefined) return `${value < 0 ? "−" : ""}${symbol}${said}`;
  return `${currency} ${value < 0 ? "-" : ""}${said}`;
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
