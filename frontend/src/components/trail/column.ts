import { createContext, useContext, useEffect } from "react";
import { usePathname, useRouter } from "next/navigation";

import { name, skip } from "@/lib/trail";

/** The address of the page of a column that is not the one of the address bar, and the page that stands after it. */
export const Column = createContext<{ path?: string; next?: string }>({});

/** The path of this page, in its column or in the address bar. */
export function usePagePath() {
  const current = usePathname();
  return useContext(Column).path ?? current;
}

/** The page that was opened from this one, where both stand side by side. */
export const useNextPath = () => useContext(Column).next;

/** Say what this page is called, for the way back to it. */
export function useCalled(said?: string) {
  const path = usePagePath();
  useEffect(() => {
    if (said) name(path, said);
  }, [path, said]);
}

/** A page whose figure is one transaction alone is that transaction: go there at once. A column keeps what it has. */
export function useDirect(id: string | null | undefined) {
  const router = useRouter();
  const current = usePathname();
  const column = useContext(Column).path;
  useEffect(() => {
    if (!id || column !== undefined) return;
    skip(current);
    router.replace(`/transactions/${id}`);
  }, [id, column, current, router]);
}
