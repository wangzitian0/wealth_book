// Where one came from: the pages of the way down from a report to a transaction. It names them in the bar, and on a
// wide screen the last three of them stand side by side. A visit keeps it.

import { useSyncExternalStore } from "react";

export interface Trail {
  paths: string[];
  /** What each page called itself. */
  names: Record<string, string>;
}

const KEY = "trail";
const EMPTY: Trail = { paths: [], names: {} };
/** The pages that a way starts at. */
const HOME = ["/", "/more"];
const ROOTS = [...HOME, "/transactions", "/chat"];
const REPORTS = ["/balance-sheet", "/income-statement", "/cash-flow"];

let held: Trail | undefined;
let last: string | undefined; // the page that was open before this one
let passed: string | undefined; // a page that handed on at once: it is no step
const listeners = new Set<() => void>();

const read = (): Trail => {
  if (held) return held;
  try {
    held = JSON.parse(window.sessionStorage.getItem(KEY) ?? "null") ?? EMPTY;
  } catch {
    held = EMPTY; // its storage is shut
  }
  return held!;
};

function write(next: Trail) {
  held = next;
  try {
    window.sessionStorage.setItem(KEY, JSON.stringify(next));
  } catch {
    // It stays for this page only.
  }
  listeners.forEach((listener) => listener());
}

export const isReport = (path: string) => REPORTS.some((of) => path === of || path.startsWith(`${of}/`));

/** Whether a page is a step of a way down: a report, what is under one, or a transaction that was reached so. */
export const isStep = (path: string, trail: string[]) =>
  isReport(path) || (path.startsWith("/transactions/") && isReport(trail[0] ?? ""));

/** The way after a page was opened: a page that is on it cuts it there, one from Home starts it anew. */
export function follow(paths: string[], to: string, from?: string): string[] {
  if (ROOTS.includes(to)) return HOME.includes(to) ? [] : [to];
  const at = paths.indexOf(to);
  if (at >= 0) return paths.slice(0, at + 1);
  if (from === undefined || HOME.includes(from)) return [to];
  return [...(paths.length > 0 ? paths : [from]), to];
}

export function arrive(path: string) {
  if (path === passed) return;
  passed = undefined;
  const trail = read();
  const paths = follow(trail.paths, path, last);
  last = path;
  if (paths.join() !== trail.paths.join()) write({ ...trail, paths });
}

/** A page that goes straight on to another is taken off the way. */
export function skip(path: string) {
  const trail = read();
  const at = trail.paths.indexOf(path);
  passed = path;
  if (at < 0) return;
  last = trail.paths[at - 1];
  write({ ...trail, paths: trail.paths.slice(0, at) });
}

/** A row of an earlier column was chosen: the way ends at that column before the next page is added. */
export function cut(at: string) {
  const trail = read();
  const index = trail.paths.indexOf(at);
  if (index < 0) return;
  last = at;
  write({ ...trail, paths: trail.paths.slice(0, index + 1) });
}

export function name(path: string, said: string) {
  const trail = read();
  if (trail.names[path] !== said) write({ ...trail, names: { ...trail.names, [path]: said } });
}

export function useTrail(): Trail {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => void listeners.delete(listener);
    },
    read,
    () => EMPTY,
  );
}
