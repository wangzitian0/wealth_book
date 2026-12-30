// The reporting standards that a person can choose, by the names that the server takes.

export const STANDARDS = [
  ["personal_us_gaap_like", "US-like"],
  ["personal_hkfrs_like", "HK-like"],
] as const;

export type Standard = (typeof STANDARDS)[number][0];

/** The one that a stored setting means: none, and any that is not known, is the first. */
export function standardOf(stored: string | null | undefined): Standard {
  return STANDARDS.find(([id]) => id === stored)?.[0] ?? STANDARDS[0][0];
}

export function standardName(stored: string | null | undefined): string {
  return STANDARDS.find(([id]) => id === standardOf(stored))![1];
}
