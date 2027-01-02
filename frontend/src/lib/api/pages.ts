// The data of the pages that record one, list the rows of all files and show one asset, and the price switch.

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { get, patch, post } from "./client";
import type { ChangeSaid, NewEntry } from "./queries";
import type { components } from "./schema";

export type Tried = components["schemas"]["TriedEntry"];
export type StoredPrice = components["schemas"]["StoredPrice"];

/** What the books would make of a note that is not kept yet: none until there is one to try. */
export function useForeseen(tried: Tried | undefined) {
  return useQuery({
    queryKey: ["reports", "foreseen", tried],
    queryFn: () => post("/journal-entries/preview", tried),
    enabled: tried !== undefined,
    placeholderData: keepPreviousData,
  });
}

export interface Recorded {
  entry: NewEntry;
  category: components["schemas"]["CategoryChange"]["category"] | null;
  labels: { group_id: string; tag_id: string }[];
}

/** A note, by the one booking of notes, and then what the person says of it, as of any transaction. `unsaid`: why not
 * all of that was taken, when the money is recorded already. */
export function useRecord() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async ({ entry, category, labels }: Recorded) => {
      const { id } = await post("/journal-entries", entry);
      const say = (said: ChangeSaid) => post(`/transactions/${id}/words` as "/transactions/{transaction_id}/words", said);
      try {
        if (category) await say({ aspect: "category", category, for_payer: false });
        for (const { group_id, tag_id } of labels) {
          await say({ aspect: "tag", group_id, posting: null, tag_ids: [tag_id], reset: false });
        }
      } catch (error) {
        return { id, unsaid: (error as Error).message };
      }
      return { id, unsaid: null };
    },
    onSettled: () => client.invalidateQueries({ queryKey: ["reports"] }),
  });
}

/** Every row of every file, what the books say of it and what its file says of its account. */
export function useAllRows() {
  return useQuery({
    queryKey: ["reports", "all-rows"],
    queryFn: async () => {
      const [rows, said, headers] = await Promise.all([
        get("/source-rows", { limit: "5000" }),
        get("/book-rows"),
        get("/file-headers"),
      ]);
      return { rows: rows.items.filter((row) => row.transaction), said: said.items, headers: headers.items, limited: rows.items.length === 5000 };
    },
    placeholderData: keepPreviousData,
  });
}

/** Every price of one security that was stated or fetched. */
export function usePrices(symbol: string | undefined) {
  return useQuery({
    queryKey: ["reports", "prices", symbol],
    queryFn: async () => (await get("/prices", { symbol })).items,
    enabled: symbol !== undefined,
  });
}

export function useSaveMarket() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (fetch_prices: boolean) => patch("/settings", { fetch_prices }),
    // Turned on, the server asks for what was left out: the reports are other ones then.
    onSuccess: (saved) => {
      client.setQueryData(["settings"], saved);
      return client.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

export type Gaps = components["schemas"]["GapList"];

/** Each run of months that no file holds, with what the balance did across it. */
export function useGaps(start: string | undefined, end: string) {
  return useQuery({
    queryKey: ["reports", "gaps", start, end],
    queryFn: () => get("/reports/gaps", { start_date: start!, end_date: end }),
    enabled: start !== undefined,
  });
}
