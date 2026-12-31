import { createContext } from "react";

/** On a wide screen the first transaction of the audit stands beside the list before one is opened: its id. */
export const Chosen = createContext<string | null>(null);
