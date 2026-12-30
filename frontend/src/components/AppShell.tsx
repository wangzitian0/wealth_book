import Link from "next/link";
import { Fragment } from "react";

import { InstallPrompt } from "@/components/InstallPrompt";
import { ThemeSwitch } from "@/components/ThemeSwitch";

export interface NavItem {
  href: string;
  label: string;
  /** How many things wait there. */
  count?: number;
  /** A tab of the bar of a phone. The others are under More there. */
  tab?: boolean;
}

// The way of a phone to the screens that its bar has no room for.
const MORE: NavItem = { href: "/more", label: "More" };

interface Props {
  nav: NavItem[];
  current: string;
  email: string;
  onSignOut: () => void;
  onAdd: () => void;
  error?: string;
  children: React.ReactNode;
}

/** The frame of every screen: a sidebar on a wide screen, one row of tabs at the bottom on a phone. */
export function AppShell({ nav, current, email, onSignOut, onAdd, error, children }: Props) {
  const beforeAdd = nav.filter((item) => item.tab)[1]?.href;
  return (
    <div className="min-h-dvh md:pl-56">
      <header className="flex items-center justify-between gap-3 border-b bg-surface-card px-4 py-3 md:fixed md:inset-y-0 md:left-0 md:w-56 md:flex-col md:items-stretch md:justify-start md:border-b-0 md:border-r">
        <span className="font-semibold">wealth_book</span>
        <nav
          aria-label="Main"
          className="fixed inset-x-0 bottom-0 z-10 flex border-t bg-surface-card md:static md:mt-4 md:flex-1 md:flex-col md:gap-1 md:border-t-0"
        >
          {[...nav, MORE].map(({ href, label, count, tab }) => {
            // A page under a screen, as that of one file, is of that screen.
            const here = current === href || current.startsWith(`${href}/`);
            const shown = href === MORE.href ? "md:hidden" : tab ? "" : "hidden md:block";
            return (
              <Fragment key={href}>
                <Link
                  href={href}
                  aria-current={here ? "page" : undefined}
                  className={`relative min-w-0 grow basis-0 px-0.5 py-4 text-center text-xs md:flex-none md:rounded-md md:px-3 md:py-2 md:text-left md:text-sm ${shown} ${
                    here ? "bg-accent-muted font-medium text-accent" : "text-content-muted hover:bg-surface-muted"
                  }`}
                >
                  {label}
                  {count ? (
                    <span className="badge-warning absolute right-1 top-0 px-1 py-0 md:static md:ml-1 md:px-1.5 md:py-0.5">
                      {count}
                    </span>
                  ) : null}
                </Link>
                {href === beforeAdd && (
                  // In the middle of the row of a phone, and above the pages of a wide screen.
                  <button
                    type="button"
                    aria-label="Add"
                    onClick={onAdd}
                    className="flex-none basis-11 py-4 text-lg font-medium leading-4 text-accent hover:bg-accent-muted md:order-first md:basis-auto md:rounded-md md:px-3 md:py-2 md:text-left md:text-sm"
                  >
                    {/* On a phone the sign alone: the row has no room for a word more. */}
                    <span aria-hidden="true">
                      +<span className="hidden md:inline"> Add</span>
                    </span>
                  </button>
                )}
              </Fragment>
            );
          })}
        </nav>
        <div className="flex min-w-0 items-center gap-2 md:flex-col md:items-stretch">
          <span className="truncate text-xs text-content-muted">{email}</span>
          <ThemeSwitch />
          <button type="button" onClick={onSignOut} className="btn-secondary shrink-0 py-1 text-sm">
            Sign out
          </button>
        </div>
      </header>
      <main className="mx-auto max-w-4xl px-4 pb-24 pt-6 md:px-8 md:pb-10">
        <InstallPrompt />
        {error && (
          <p role="alert" className="alert-error mb-4">
            {error}
          </p>
        )}
        {children}
      </main>
    </div>
  );
}
