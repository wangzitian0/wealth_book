// Whether the screen has room for a list and the thing chosen in it beside each other.

import { useSyncExternalStore } from "react";

const WIDE = "(min-width: 1024px)";

function heard(changed: () => void) {
  const query = matchMedia(WIDE);
  query.addEventListener("change", changed);
  return () => query.removeEventListener("change", changed);
}

/** False while the server renders, and until the browser has said how wide it is. */
export function useWide(): boolean {
  return useSyncExternalStore(
    heard,
    () => matchMedia(WIDE).matches,
    () => false,
  );
}
