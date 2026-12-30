// The pages that were opened, each a tab of a wide screen until it is closed. They stay in this browser, and are one
// list for all its windows.

import { useEffect, useState } from "react";

const KEY = "open-tabs";

const kept = (): string[] => JSON.parse(localStorage.getItem(KEY) ?? "[]");

/** The next person at this browser finds no page of this one. */
export const forgetTabs = () => localStorage.removeItem(KEY);

/** The tabs, with one for the page at `current` unless it is home. Read in the browser only. */
export function useOpenTabs(current: string) {
  const [tabs, setTabs] = useState(kept);
  const [shown, setShown] = useState<string>();
  // Another page is shown: it gets a tab. One that is closed while it is shown stays closed.
  if (current !== shown) {
    setShown(current);
    if (current !== "/" && !tabs.includes(current)) setTabs([...tabs, current]);
  }
  useEffect(() => localStorage.setItem(KEY, JSON.stringify(tabs)), [tabs]);
  useEffect(() => {
    const another = (event: StorageEvent) => {
      if (event.key === KEY && event.newValue) setTabs(kept());
    };
    window.addEventListener("storage", another);
    return () => window.removeEventListener("storage", another);
  }, []);
  return { tabs, close: (href: string) => setTabs((all) => all.filter((of) => of !== href)) };
}
