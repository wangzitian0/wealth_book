"use client";

import {
  type InvalidateOptions,
  type InvalidateQueryFilters,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import { useState } from "react";

import "@/lib/install"; // listens from the first page on

/** A change makes old also what is being read just then. Such a read is let finish and asked once more: dropping it
 * would not stop the server, which would then work out the same answer twice at once. */
class Client extends QueryClient {
  override async invalidateQueries(filters?: InvalidateQueryFilters, options?: InvalidateOptions) {
    const underWay = new Set(this.getQueryCache().findAll({ ...filters, fetchStatus: "fetching" }));
    const kept = { ...options, cancelRefetch: false };
    await super.invalidateQueries(filters, kept);
    if (underWay.size === 0) return;
    const predicate: InvalidateQueryFilters["predicate"] = (query) => underWay.has(query);
    await super.invalidateQueries({ ...filters, predicate }, kept);
  }
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () => new Client({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } }),
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
