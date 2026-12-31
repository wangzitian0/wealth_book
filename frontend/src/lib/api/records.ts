// Everything that was put in, files and what was typed, as the server lists it.

import { useQuery } from "@tanstack/react-query";

import { get } from "./client";
import type { components } from "./schema";
import type { FileState } from "./queries";

export type RecordOrder = "period" | "added";
export type FileRecord = components["schemas"]["Record"];

/** Asked anew when a file moves on, and, as its key is under "reports", when what was typed changes. */
export function useRecords(order: RecordOrder, files: FileState[] | undefined) {
  return useQuery({
    queryKey: ["reports", "records", order, files?.map((file) => [file.id, file.stage_at, file.booked])],
    queryFn: async () => (await get("/records", { order })).items,
    enabled: files !== undefined,
    placeholderData: (before) => before,
  });
}
