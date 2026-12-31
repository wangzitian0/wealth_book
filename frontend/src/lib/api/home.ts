// What Home alone asks the server for.

import { keepPreviousData, useQuery } from "@tanstack/react-query";

import { get } from "./client";

const SHOWN = 8;

/** The latest movements of money of these days. What moved none, as a struck one, is not among them. */
export function useLatest(start: string, end: string, enabled: boolean) {
  return useQuery({
    queryKey: ["reports", "latest", start, end],
    queryFn: async () =>
      (await get("/transactions", { start, end, limit: String(4 * SHOWN) })).items
        .filter((of) => of.moved.length > 0)
        .slice(0, SHOWN),
    enabled,
    placeholderData: keepPreviousData,
  });
}
