import { createContext, useContext, useEffect } from "react";
import { usePathname } from "next/navigation";

import { name } from "@/lib/trail";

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
