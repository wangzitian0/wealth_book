// Sums of the server's decimal strings, without a float: money has at most eight places here.

const PLACES = 8;
const SCALE = 10n ** BigInt(PLACES);

function scaled(value: string): bigint {
  const [whole, fraction = ""] = value.replace("-", "").split(".");
  const found = BigInt(whole || "0") * SCALE + BigInt(fraction.slice(0, PLACES).padEnd(PLACES, "0"));
  return value.startsWith("-") ? -found : found;
}

function written(value: bigint): string {
  const [sign, size] = value < 0n ? ["-", -value] : ["", value];
  return `${sign}${size / SCALE}.${String(size % SCALE).padStart(PLACES, "0")}`;
}

export const add = (...values: string[]) => written(values.reduce((sum, of) => sum + scaled(of), 0n));
export const negate = (value: string) => written(-scaled(value));
export const isZero = (value: string) => scaled(value) === 0n;
export const isNegative = (value: string) => scaled(value) < 0n;
/** The part of `value` in `whole`, sizes alone: 0 to 1. Only for what to show, never for a figure. */
export function share(value: string, whole: string): number {
  const size = (of: bigint) => (of < 0n ? -of : of);
  const all = size(scaled(whole));
  return all === 0n ? 0 : Number((size(scaled(value)) * 10000n) / all) / 10000;
}
/** Largest first, by size. */
export const bySize = (a: string, b: string) => {
  const [first, second] = [scaled(a), scaled(b)].map((of) => (of < 0n ? -of : of));
  return first === second ? 0 : first > second ? -1 : 1;
};
