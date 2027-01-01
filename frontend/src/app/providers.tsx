"use client";

import {
  type InvalidateOptions,
  type InvalidateQueryFilters,
  QueryClient,
  QueryClientProvider,
} from "@tanstack/react-query";
import { useState } from "react";

import "@/lib/install"; // listens from the first page on

/** The library lets a first read that is still under way stand for the read that a change asks for, and so shows what
 * was there before the change. After what a person did, such a read is dropped here and asked again.
 *
 * With `cancelRefetch: false` every read under way is let finish and then asked once more. That is for a change that
 * comes by itself, as a file that gets into the books: dropping a read does not stop the server, which would then work
 * out the same answer twice at once. It is asked once more even if its page has been left meanwhile: else the page
 * would open next on what was there before the change. */
class Client extends QueryClient {
  override async invalidateQueries(filters?: InvalidateQueryFilters, options?: InvalidateOptions) {
    if (options?.cancelRefetch !== false) {
      await this.cancelQueries({
        ...filters,
        predicate: (query) => query.state.data === undefined && (filters?.predicate?.(query) ?? true),
      });
      return super.invalidateQueries(filters, options);
    }
    const underWay = new Set(this.getQueryCache().findAll({ ...filters, fetchStatus: "fetching" }));
    await super.invalidateQueries(filters, options);
    if (underWay.size === 0) return;
    await Promise.all([...underWay].map((query) => query.promise?.catch(() => undefined))); // also of a page that was left
    await super.invalidateQueries({ ...filters, refetchType: "all", predicate: (query) => underWay.has(query) }, options);
  }
}

export function Providers({ children }: { children: React.ReactNode }) {
  const [client] = useState(
    () => new Client({ defaultOptions: { queries: { retry: false, refetchOnWindowFocus: false } } }),
  );
  return <QueryClientProvider client={client}>{children}</QueryClientProvider>;
}
