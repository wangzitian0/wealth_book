import { Bell as BellIcon, LayoutGrid, LogOut, PanelLeftClose, PanelLeftOpen, Plus } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { Fragment, useState } from "react";

import { InstallPrompt } from "@/components/InstallPrompt";
import { MoreMenu } from "@/components/MoreMenu";
import { type NavItem, screenOf } from "@/components/navigation";
import { OpenTabs } from "@/components/OpenTabs";
import { TrailView } from "@/components/trail/TrailView";
import { isReport, useTrail } from "@/lib/trail";
import { ThemeSwitch } from "@/components/ThemeSwitch";

// The way to the screens that the sidebar and the bar of a phone leave to the menu.
const MORE: NavItem = { href: "/more", label: "more", icon: LayoutGrid };

interface Props {
  nav: NavItem[];
  current: string;
  email: string;
  onSignOut: () => void;
  onAdd: () => void;
  /** How many things are to do. */
  toDo: number;
  error?: string;
  /** The files by their id, to name the tab of the page of each. */
  files?: { id: string; name: string }[];
  /** The picker of the period, on the pages that show one. */
  period?: React.ReactNode;
  children: React.ReactNode;
}

/** How a page is named on its tab. A page under Files is that of one file, and takes its name. */
function tabName(t: ReturnType<typeof useTranslations<"app">>, nav: NavItem[], files: Props["files"], href: string, called: Record<string, string>) {
  // A page of a statement says its own name; a transaction stays "Transaction".
  if (called[href] && isReport(href)) return called[href];
  const screen = [...nav, MORE].find((of) => of.href === href);
  if (screen) return t(`nav.${screen.label}`);
  if (href.startsWith("/transactions/")) return t("tabs.transaction");
  if (!href.startsWith("/files/")) return href;
  return files?.find((of) => href === `/files/${of.id}`)?.name ?? t("tabs.file");
}

/** The way to what is to do, with how much of it there is: on every page. */
function Bell({ count, className = "" }: { count: number; className?: string }) {
  const t = useTranslations("statements");
  return (
    <Link href="/todo" aria-label={t("todo", { count })} className={`relative inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-full border bg-surface-card hover:bg-surface-muted ${className}`}>
      <BellIcon className="h-5 w-5" aria-hidden="true" />
      {count > 0 && (
        <span className="absolute -right-1 -top-0.5 min-w-[19px] rounded-full bg-status-error px-[5px] text-center text-xs font-bold leading-[19px] text-content-inverse">
          {count}
        </span>
      )}
    </Link>
  );
}

/** The statements: each has a second column, for the level under a line. */


/** How wide a page may be: those that stand in several columns take more room than a column of text. */
function widthOf(current: string, menu: boolean) {
  if (menu || current === "/" || current.startsWith("/files/")) return "max-w-7xl";
  return isReport(current) || current.startsWith("/transactions/") ? "max-w-7xl" : "max-w-4xl";
}

/** The frame of every screen: on a wide screen a sidebar that folds to its icons, tabs of the opened pages above the
 * page, and the menu under More beside each page of it; on a phone one row of tabs at the bottom. Above the page stays a
 * header with the period, where the page has one, and on a phone the bell. The theme and the way out are in the sidebar;
 * a phone has them under More. */
export function AppShell({ nav, current, email, onSignOut, onAdd, toDo, error, files, period, children }: Props) {
  const called = useTrail().names;
  const t = useTranslations("app");
  const tabs = nav.filter((item) => item.tab);
  const beforeAdd = tabs[1]?.href;
  const screen = screenOf(current);
  // A part of Home and a page of the menu are of those.
  const section = current === MORE.href || screen?.more ? MORE.href : screen?.fromHome ? "/" : screen?.href;
  // The page of one file takes the whole width: its pages stand beside its rows.
  const menu = section === MORE.href && !current.startsWith("/files/");
  const links = [
    ...tabs.map((item) => ({ ...item, to: item.href, shown: "" })),
    // A screen with room for the menu beside its pages opens the first of them; a narrower one opens the menu.
    { ...MORE, to: MORE.href, shown: "lg:hidden" },
    { ...MORE, to: nav.find((item) => item.more)!.href, shown: "!hidden lg:!flex" },
  ];
  const [folded, setFolded] = useState(false);
  // What only a wide screen folds away: the words stay for one who hears the page.
  const words = folded ? "md:sr-only" : "";
  const Fold = folded ? PanelLeftOpen : PanelLeftClose;
  return (
    <div className={`min-h-dvh print:pl-0 ${folded ? "md:pl-16" : "md:pl-56"}`}>
      {/* On a phone it holds the tabs at the bottom and nothing else. */}
      <header
        className={`print:hidden max-md:contents md:fixed md:inset-y-0 md:left-0 md:flex md:flex-col md:gap-3 md:border-r md:bg-surface-card md:px-2.5 md:py-3.5 ${
          folded ? "md:w-16 md:px-2" : "md:w-56"
        }`}
      >
        <div className="flex items-center justify-between gap-2 max-md:hidden">
          <span className={`px-2 font-bold ${words}`}>wealth_book</span>
          <button
            type="button"
            aria-label={folded ? t("expandSidebar") : t("collapseSidebar")}
            className="hidden rounded-xl p-1.5 text-content-muted hover:bg-surface-muted md:block"
            onClick={() => setFolded(!folded)}
          >
            <Fold className="h-4 w-4" />
          </button>
        </div>
        <nav
          aria-label={t("mainNav")}
          className="fixed inset-x-3 bottom-[calc(8px+env(safe-area-inset-bottom))] z-10 flex rounded-full px-1.5 py-[3px] max-md:glass md:static md:mt-4 md:min-h-0 md:flex-1 md:flex-col md:gap-1 md:overflow-y-auto md:rounded-none md:p-0"
        >
          {links.map(({ href, to, label, icon: Icon, shown }) => {
            const here = href === section;
            return (
              <Fragment key={to}>
                <Link
                  href={to}
                  aria-current={here ? "page" : undefined}
                  title={folded ? t(`nav.${label}`) : undefined}
                  className={`flex min-h-[52px] min-w-0 grow basis-0 flex-col items-center justify-center gap-px rounded-full px-0.5 text-center text-xs md:min-h-12 md:rounded-xl md:flex-none md:flex-row md:justify-start md:gap-2.5 md:px-3 md:text-left md:text-[15px] ${shown} ${
                    here ? "bg-accent-muted font-bold text-accent" : "text-content-muted hover:bg-surface-muted"
                  }`}
                >
                  <Icon className="h-[22px] w-[22px] shrink-0 md:h-5 md:w-5" strokeWidth={here ? 2.3 : 1.8} />
                  <span className={words}>{t(`nav.${label}`)}</span>
                </Link>
                {href === beforeAdd && (
                  <button
                    type="button"
                    aria-label={t("add")}
                    onClick={onAdd}
                    title={folded ? t("add") : undefined}
                    className="flex min-h-[52px] min-w-0 grow basis-0 flex-col items-center justify-center gap-px rounded-full text-xs text-content-muted md:min-h-12 md:rounded-xl md:flex-none md:flex-row md:gap-2.5 md:bg-accent md:px-3 md:text-[15px] md:font-bold md:text-content-inverse md:hover:bg-accent-hover"
                  >
                    <span className="flex h-[34px] w-[34px] shrink-0 items-center justify-center rounded-full bg-accent text-content-inverse md:h-5 md:w-5 md:bg-transparent">
                      <Plus className="h-5 w-5" aria-hidden="true" />
                    </span>
                    <span className={words}>{t("add")}</span>
                  </button>
                )}
              </Fragment>
            );
          })}
        </nav>
        <div className="flex min-w-0 flex-col gap-2 max-md:hidden">
          <span className={`truncate text-xs text-content-muted ${words}`}>{email}</span>
          <ThemeSwitch folded={folded} />
          <button type="button" onClick={onSignOut} className="btn-secondary shrink-0 py-1 text-sm">
            {folded && <LogOut className="mx-auto hidden h-4 w-4 md:block" />}
            <span className={words}>{t("signOut")}</span>
          </button>
        </div>
      </header>
      {/* Paper holds the report alone: no tabs, no period and no offer to install. */}
      {/* On a phone a page with no period has no bar: its bell floats at the end of the row of its title. */}
      <div className={`top-0 z-20 print:hidden md:sticky md:glass md:[--glass-tint:var(--background)] lg:relative ${period ? "sticky glass [--glass-tint:var(--background)]" : "max-md:absolute max-md:right-0"}`}>
        <div className="hidden items-center gap-2 pr-4 md:flex">
          <div className="min-w-0 flex-1">
            {/* The page of one asset is of the tab of the assets: its address without the thing would show nothing. */}
            <OpenTabs current={current === "/assets/item" ? "/assets" : current} name={(href) => tabName(t, nav, files, href, called)} />
          </div>
          <Bell count={toDo} />
        </div>
        <div className={`flex items-center gap-1 px-2 py-1.5 md:px-8 ${period ? "md:border-t" : "px-3 pt-[7px] md:hidden"}`}>
          {period}
          <Bell count={toDo} className="ml-auto md:hidden" />
        </div>
      </div>
      <main className={`mx-auto px-3.5 pb-[calc(var(--bar-clear)+22px)] md:px-8 ${period ? "pt-3" : "pt-4"} md:pb-10 print:max-w-none print:p-0 ${widthOf(current, menu)}`}>
        <div className={`print:hidden ${period ? "" : "max-md:[&>*]:mr-12"}`}>
          <InstallPrompt />
        </div>
        {error && (
          <p role="alert" className="alert-error mb-4">
            {error}
          </p>
        )}
        {menu ? (
          <div className="lg:grid lg:grid-cols-[17rem_minmax(0,1fr)] lg:items-start lg:gap-6 print:block">
            <div className="hidden lg:sticky lg:top-4 lg:block print:hidden">
              <MoreMenu current={current} />
            </div>
            <div className="min-w-0 max-w-4xl">{children}</div>
          </div>
        ) : (
          <TrailView path={current}>{children}</TrailView>
        )}
      </main>
    </div>
  );
}
