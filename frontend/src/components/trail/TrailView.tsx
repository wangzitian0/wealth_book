"use client";

// The bar of the way down, and on a wide screen its columns: up to three of its pages side by side, the row that leads
// to the next one marked. A narrow screen has one page, and the same bar.

import { ChevronLeft } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Fragment, Suspense, useEffect } from "react";

import { useWide } from "@/lib/wide";
import { arrive, cut, isStep, useTrail } from "@/lib/trail";

import { Column } from "./column";
import { pageAt } from "./pages";

function Bar({ paths, names }: { paths: string[]; names: Record<string, string> }) {
  const t = useTranslations("app");
  const router = useRouter();
  const said = useSearchParams().toString();
  const shown = paths.slice(-3);
  const to = (path: string) => (said ? `${path}?${said}` : path);
  return (
    // On a phone with no period bar the bell stands at the end of this row.
    <div className={`-ml-2 mb-2 flex min-h-11 items-center gap-1 text-sm print:hidden ${paths.at(-1)?.startsWith("/transactions/") ? "max-md:pr-12" : ""}`}>
      <button
        type="button"
        aria-label={t("back")}
        className="flex h-11 w-9 shrink-0 items-center justify-center text-accent"
        onClick={() => (window.history.length > 1 ? router.back() : router.push("/"))}
      >
        <ChevronLeft aria-hidden="true" className="h-[22px] w-[22px]" />
      </button>
      {/* The page names itself in its heading: the bar says the way to it, and names it for a screen reader only. */}
      <nav aria-label={t("trail")} className="flex min-w-0 items-center gap-1.5">
        {paths.length > 3 && <span className="text-content-faint">… ›</span>}
        {shown.map((path, at) => (
          <Fragment key={path}>
            {at === shown.length - 1 ? (
              <span aria-current="page" className="sr-only">
                {names[path]}
              </span>
            ) : (
              <>
                <Link href={to(path)} className="min-w-0 truncate text-accent">
                  {names[path]}
                </Link>
                <span className="text-content-faint">›</span>
              </>
            )}
          </Fragment>
        ))}
      </nav>
    </div>
  );
}

export function TrailView({ path, children }: { path: string; children: React.ReactNode }) {
  const { paths, names } = useTrail();
  const wide = useWide();
  useEffect(() => arrive(path), [path]);
  const step = isStep(path, paths);
  // Until the way has this page, it stands alone.
  const known = step && paths.at(-1) === path;
  const columns = known && wide ? paths.slice(-3) : [];
  return (
    <>
      {step && <Suspense>{<Bar paths={known ? paths : [path]} names={names} />}</Suspense>}
      {columns.length > 1 ? (
        <div className="grid items-start gap-4" style={{ gridTemplateColumns: `repeat(${columns.length}, minmax(0, 1fr))` }}>
          {columns.map((of, at) => {
            const last = at === columns.length - 1;
            return (
              <div
                key={of}
                className="max-h-[calc(100dvh-9rem)] min-w-0 overflow-y-auto overscroll-contain pb-4"
                // After the link took the click: cut before that, its column is gone and the browser loads the page anew.
                onClick={(event) => {
                  if (!last && event.defaultPrevented && (event.target as HTMLElement).closest("a")) cut(of);
                }}
              >
                <Column.Provider value={last ? {} : { path: of, next: columns[at + 1] }}>
                  {last ? children : <Suspense>{pageAt(of)}</Suspense>}
                </Column.Provider>
              </div>
            );
          })}
        </div>
      ) : (
        <div className={step ? "mx-auto max-w-4xl" : ""}>{children}</div>
      )}
    </>
  );
}
