import { Bell as BellIcon, LogOut, MoreHorizontal, PanelLeftClose, PanelLeftOpen, Plus } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { Fragment, useState } from "react";

import { InstallPrompt } from "@/components/InstallPrompt";
import { MoreMenu } from "@/components/MoreMenu";
import { type NavItem, screenOf } from "@/components/navigation";
import { OpenTabs } from "@/components/OpenTabs";
import { Levels } from "@/components/statements/Levels";
import { ThemeSwitch } from "@/components/ThemeSwitch";

// The way to the screens that the sidebar and the bar of a phone leave to the menu.
const MORE: NavItem = { href: "/more", label: "more", icon: MoreHorizontal };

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
function tabName(t: ReturnType<typeof useTranslations<"app">>, nav: NavItem[], files: Props["files"], href: string) {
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
    <Link href="/todo" aria-label={t("todo", { count })} className={`relative inline-flex h-11 w-11 shrink-0 items-center justify-center rounded-md hover:bg-surface-muted ${className}`}>
      <BellIcon className="h-5 w-5" aria-hidden="true" />
      {count > 0 && <span className="badge-warning absolute right-0 top-0 px-1 py-0">{count}</span>}
    </Link>
  );
}

/** The statements: each has a second column, for the level under a line. */
const STATEMENTS = ["/balance-sheet", "/income-statement", "/cash-flow"];

/** How wide a page may be: those that stand in several columns take more room than a column of text. */
function widthOf(current: string, menu: boolean) {
  if (menu || current === "/" || current.startsWith("/files/")) return "max-w-7xl";
  return STATEMENTS.includes(current) ? "max-w-6xl" : "max-w-4xl";
}

/** The frame of every screen: on a wide screen a sidebar that folds to its icons, tabs of the opened pages above the
 * page, and the menu under More beside each page of it; on a phone one row of tabs at the bottom. Above the page stays a
 * header with the period, where the page has one, and on a phone the bell. The theme and the way out are in the sidebar;
 * a phone has them under More. */
export function AppShell({ nav, current, email, onSignOut, onAdd, toDo, error, files, period, children }: Props) {
  const t = useTranslations("app");
  const tabs = nav.filter((item) => item.tab);
  const beforeAdd = tabs[1]?.href;
  const screen = screenOf(current);
  // A part of Home and a page of the menu are of those.
  const section = current === MORE.href || screen?.more ? MORE.href : screen?.fromHome ? "/" : screen?.href;
  // The page of one file takes the whole width: its pages stand beside its rows.
  const menu = section === MORE.href && !current.startsWith("/files/");
  const links = [
    ...tabs.map((item) => ({ ...item, to: item.href, shown: "md:flex" })),
    // A screen with room for the menu beside its pages opens the first of them; a narrower one opens the menu.
    { ...MORE, to: MORE.href, shown: "md:flex lg:hidden" },
    { ...MORE, to: nav.find((item) => item.more)!.href, shown: "hidden lg:flex" },
  ];
  const [folded, setFolded] = useState(false);
  // What only a wide screen folds away: the words stay for one who hears the page.
  const words = folded ? "md:sr-only" : "";
  const Fold = folded ? PanelLeftOpen : PanelLeftClose;
  return (
    <div className={`min-h-dvh print:pl-0 ${folded ? "md:pl-16" : "md:pl-56"}`}>
      {/* On a phone it holds the tabs at the bottom and nothing else. */}
      <header
        className={`print:hidden max-md:contents md:fixed md:inset-y-0 md:left-0 md:flex md:flex-col md:gap-3 md:border-r md:bg-surface-card md:px-4 md:py-3 ${
          folded ? "md:w-16 md:px-2" : "md:w-56"
        }`}
      >
        <div className="flex items-center justify-between gap-2 max-md:hidden">
          <span className={`font-semibold ${words}`}>wealth_book</span>
          <button
            type="button"
            aria-label={folded ? t("expandSidebar") : t("collapseSidebar")}
            className="hidden rounded-md p-1.5 text-content-muted hover:bg-surface-muted md:block"
            onClick={() => setFolded(!folded)}
          >
            <Fold className="h-4 w-4" />
          </button>
        </div>
        <nav
          aria-label={t("mainNav")}
          className="fixed inset-x-0 bottom-0 z-10 flex border-t bg-surface-card md:static md:mt-4 md:min-h-0 md:flex-1 md:flex-col md:gap-1 md:overflow-y-auto md:border-t-0"
        >
          {links.map(({ href, to, label, icon: Icon, shown }) => {
            const here = href === section;
            return (
              <Fragment key={to}>
                <Link
                  href={to}
                  aria-current={here ? "page" : undefined}
                  title={folded ? t(`nav.${label}`) : undefined}
                  className={`min-w-0 grow basis-auto px-0.5 py-4 text-center text-xs md:flex-none md:items-center md:gap-2 md:rounded-md md:px-3 md:py-2 md:text-left md:text-sm ${shown} ${
                    here ? "bg-accent-muted font-medium text-accent" : "text-content-muted hover:bg-surface-muted"
                  }`}
                >
                  <Icon className="hidden h-4 w-4 shrink-0 md:block" />
                  <span className={words}>{t(`nav.${label}`)}</span>
                </Link>
                {href === beforeAdd && (
                  <button
                    type="button"
                    aria-label={t("add")}
                    onClick={onAdd}
                    title={folded ? t("add") : undefined}
                    className="flex flex-none basis-11 items-center justify-center gap-2 py-4 text-sm font-medium text-accent hover:bg-accent-muted md:basis-auto md:justify-start md:rounded-md md:px-3 md:py-2"
                  >
                    <Plus className="h-4 w-4 shrink-0" />
                    {/* On a phone the sign alone: the row has no room for a word more. */}
                    <span className={`hidden ${folded ? "" : "md:inline"}`}>{t("add")}</span>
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
      <div className="sticky top-0 z-20 border-b bg-surface-card print:hidden lg:static">
        <div className="hidden items-center gap-2 pr-4 md:flex">
          <div className="min-w-0 flex-1">
            {/* The page of one asset is of the tab of the assets: its address without the thing would show nothing. */}
            <OpenTabs current={current === "/assets/item" ? "/assets" : current} name={(href) => tabName(t, nav, files, href)} />
          </div>
          <Bell count={toDo} />
        </div>
        <div className={`flex items-center gap-1 px-3 py-2 md:px-8 ${period ? "md:border-t" : "md:hidden"}`}>
          {period || <span className="font-semibold">wealth_book</span>}
          <Bell count={toDo} className="ml-auto md:hidden" />
        </div>
      </div>
      <main className={`mx-auto px-4 pb-24 pt-4 md:px-8 md:pb-10 print:max-w-none print:p-0 ${widthOf(current, menu)}`}>
        <div className="print:hidden">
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
        ) : STATEMENTS.includes(current) ? (
          <Levels key={current}>{children}</Levels>
        ) : (
          children
        )}
      </main>
    </div>
  );
}
