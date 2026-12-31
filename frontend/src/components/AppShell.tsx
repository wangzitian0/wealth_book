import { LogOut, type LucideIcon, MoreHorizontal, PanelLeftClose, PanelLeftOpen, Plus } from "lucide-react";
import Link from "next/link";
import { useTranslations } from "next-intl";
import { Fragment, useState } from "react";

import { InstallPrompt } from "@/components/InstallPrompt";
import { OpenTabs } from "@/components/OpenTabs";
import { ThemeSwitch } from "@/components/ThemeSwitch";
import type en from "@/i18n/messages/en/app";

export interface NavItem {
  href: string;
  /** Its name, a key of `app.nav` of the messages. */
  label: keyof typeof en.nav;
  /** Beside the label on a wide screen, and alone in its folded sidebar. */
  icon: LucideIcon;
  /** How many things wait there. */
  count?: number;
  /** A tab of the bar of a phone. The others are under More there. */
  tab?: boolean;
}

// The way of a phone to the screens that its bar has no room for.
const MORE: NavItem = { href: "/more", label: "more", icon: MoreHorizontal };

interface Props {
  nav: NavItem[];
  current: string;
  email: string;
  onSignOut: () => void;
  onAdd: () => void;
  error?: string;
  /** The files by their id, to name the tab of the page of each. */
  files?: { id: string; name: string }[];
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

/** The frame of every screen: on a wide screen a sidebar that folds to its icons, and tabs of the opened pages above
 * the page; on a phone one row of tabs at the bottom. */
export function AppShell({ nav, current, email, onSignOut, onAdd, error, files, children }: Props) {
  const t = useTranslations("app");
  const beforeAdd = nav.filter((item) => item.tab)[1]?.href;
  // On a phone the screens under More have no tab, so More says how much waits on them.
  const waitingUnderMore = nav.filter((item) => !item.tab).reduce((sum, item) => sum + (item.count ?? 0), 0);
  const [folded, setFolded] = useState(false);
  // What only a wide screen folds away: the words stay for one who hears the page.
  const words = folded ? "md:sr-only" : "";
  const Fold = folded ? PanelLeftOpen : PanelLeftClose;
  return (
    <div className={`min-h-dvh print:pl-0 ${folded ? "md:pl-16" : "md:pl-56"}`}>
      <header
        className={`print:hidden flex items-center justify-between gap-3 border-b bg-surface-card px-4 py-3 md:fixed md:inset-y-0 md:left-0 md:flex-col md:items-stretch md:justify-start md:border-b-0 md:border-r ${
          folded ? "md:w-16 md:px-2" : "md:w-56"
        }`}
      >
        <div className="flex items-center justify-between gap-2">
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
          {[...nav, { ...MORE, count: waitingUnderMore }].map(({ href, label, icon: Icon, count, tab }) => {
            // A page under a screen, as that of one file, is of that screen.
            const here = current === href || current.startsWith(`${href}/`);
            const shown = href === MORE.href ? "md:hidden" : tab ? "" : "hidden md:flex";
            return (
              <Fragment key={href}>
                <Link
                  href={href}
                  aria-current={here ? "page" : undefined}
                  title={folded ? t(`nav.${label}`) : undefined}
                  className={`relative min-w-0 grow basis-auto px-0.5 py-4 text-center text-xs md:flex md:flex-none md:items-center md:gap-2 md:rounded-md md:px-3 md:py-2 md:text-left md:text-sm ${shown} ${
                    here ? "bg-accent-muted font-medium text-accent" : "text-content-muted hover:bg-surface-muted"
                  }`}
                >
                  <Icon className="hidden h-4 w-4 shrink-0 md:block" />
                  <span className={words}>{t(`nav.${label}`)}</span>
                  {count ? (
                    <span
                      className={`badge-warning absolute right-1 top-0 px-1 py-0 ${folded ? "" : "md:static md:px-1.5 md:py-0.5"}`}
                    >
                      {count}
                    </span>
                  ) : null}
                </Link>
                {href === beforeAdd && (
                  // In the middle of the row of a phone, and above the pages of a wide screen.
                  <button
                    type="button"
                    aria-label={t("add")}
                    onClick={onAdd}
                    title={folded ? t("add") : undefined}
                    className="flex flex-none basis-11 items-center justify-center gap-2 py-4 text-sm font-medium text-accent hover:bg-accent-muted md:order-first md:basis-auto md:justify-start md:rounded-md md:px-3 md:py-2"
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
        <div className="flex min-w-0 items-center gap-2 md:flex-col md:items-stretch">
          <span className={`truncate text-xs text-content-muted ${words}`}>{email}</span>
          <ThemeSwitch folded={folded} />
          <button type="button" onClick={onSignOut} className="btn-secondary shrink-0 py-1 text-sm">
            {folded && <LogOut className="mx-auto hidden h-4 w-4 md:block" />}
            <span className={words}>{t("signOut")}</span>
          </button>
        </div>
      </header>
      {/* Paper holds the report alone: no tabs and no offer to install. */}
      <div className="print:hidden">
        <OpenTabs current={current} name={(href) => tabName(t, nav, files, href)} />
      </div>
      {/* The page of a file shows its pages beside its rows, so it is wider. */}
      <main
        className={`mx-auto px-4 pb-24 pt-6 md:px-8 md:pb-10 print:max-w-none print:p-0 ${current.startsWith("/files/") ? "max-w-7xl" : "max-w-4xl"}`}
      >
        <div className="print:hidden">
          <InstallPrompt />
        </div>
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
