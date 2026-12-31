import { X } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { useOpenTabs } from "@/lib/tabs";

interface Props {
  current: string;
  /** How a page is named on its tab. */
  name: (href: string) => string;
}

/** Above the page of a wide screen: the pages that were opened. The arrow keys go from one to the next. */
export function OpenTabs({ current, name }: Props) {
  const router = useRouter();
  const t = useTranslations("app.tabs");
  const { tabs, close } = useOpenTabs(current);

  function arrows(event: React.KeyboardEvent) {
    const step = event.key === "ArrowRight" ? 1 : event.key === "ArrowLeft" ? -1 : 0;
    const at = tabs.indexOf(current);
    if (!step || at < 0) return;
    event.preventDefault();
    router.push(tabs[(at + step + tabs.length) % tabs.length]);
  }

  return (
    <nav aria-label={t("label")} onKeyDown={arrows} className="hidden overflow-x-auto border-b bg-surface-card md:block">
      <ul className="flex min-h-11 items-center gap-1 px-2">
        {tabs.length === 0 && <li className="px-2 text-sm text-content-muted">{t("none")}</li>}
        {tabs.map((href) => (
          <li
            key={href}
            className={`flex shrink-0 items-center rounded-md text-sm ${
              href === current ? "bg-accent-muted text-accent" : "text-content-muted hover:bg-surface-muted"
            }`}
          >
            <Link href={href} aria-current={href === current ? "page" : undefined} title={name(href)} className="max-w-48 truncate py-2 pl-3 pr-1">
              {name(href)}
            </Link>
            <button type="button" aria-label={t("close", { name: name(href) })} className="p-2" onClick={() => close(href)}>
              <X className="h-3.5 w-3.5" />
            </button>
          </li>
        ))}
      </ul>
    </nav>
  );
}
