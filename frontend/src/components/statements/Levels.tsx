// A statement and, on a wide screen, the level under the line that was chosen in it, side by side: the frame keeps a
// second column, and a panel that stands beside is put into it. A narrow screen has no room for two.

import { createContext, useContext, useEffect, useState } from "react";
import { createPortal } from "react-dom";

interface Column {
  at: HTMLElement | null;
  row?: string;
  choose: (row?: string) => void;
  taken: (is: boolean) => void;
}

const Context = createContext<Column>({ at: null, choose: () => {}, taken: () => {} });

/** The row of the statement whose level is shown beside it, and the way to say which it is. */
export function useChosenRow() {
  const { row, choose } = useContext(Context);
  return { row, choose };
}

/** The level that was chosen, for as long as the page shows what it was chosen from: `of` says what that is. Choosing
 * one leaves no row marked: a row of the tree that chose it marks itself after. */
export function useLevel<Level>(of: string): [Level | undefined, (level?: Level) => void] {
  const { choose } = useContext(Context);
  const [held, setHeld] = useState<{ of: string; level: Level }>();
  function set(level?: Level) {
    choose(undefined);
    setHeld(level === undefined ? undefined : { of, level });
  }
  return [held?.of === of ? held.level : undefined, set];
}

export function Levels({ children }: { children: React.ReactNode }) {
  const [at, setAt] = useState<HTMLDivElement | null>(null);
  const [row, choose] = useState<string>();
  const [open, taken] = useState(false);
  return (
    <Context.Provider value={{ at, row: open ? row : undefined, choose, taken }}>
      <div className="lg:grid lg:grid-cols-2 lg:items-start lg:gap-4 print:block">
        <div className="min-w-0">{children}</div>
        <div ref={setAt} className="min-w-0 lg:sticky lg:top-4 print:hidden" />
      </div>
    </Context.Provider>
  );
}

/** Puts what it is given into the second column. */
export function Beside({ children }: { children: React.ReactNode }) {
  const { at, taken } = useContext(Context);
  useEffect(() => {
    taken(true);
    return () => taken(false);
  }, [taken]);
  return at ? createPortal(children, at) : null;
}
