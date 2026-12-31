import { ChevronLeft } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useTranslations } from "next-intl";

import { screenOf } from "@/components/navigation";
import { useSaid } from "@/lib/said";

/** The statements stand under the period: a row with the way back, then the title with its note at the right. */
const STATEMENTS = ["/balance-sheet", "/income-statement", "/cash-flow"];
/** The pages that a tab of the bar opens: there is nothing to go back to. */
const TABS = ["/transactions", "/chat", "/more"];

function Back({ path }: { path: string }) {
  const t = useTranslations("app");
  const router = useRouter();
  return (
    <button
      type="button"
      aria-label={t("back")}
      className="flex h-11 w-9 shrink-0 items-center justify-center text-accent lg:hidden"
      // A page that was opened by its address has nothing before it: it leads to what it is a part of.
      onClick={() => (window.history.length > 1 ? router.back() : router.push(screenOf(path)?.more ? "/more" : "/"))}
    >
      <ChevronLeft aria-hidden="true" className="h-[22px] w-[22px]" />
    </button>
  );
}

export function PageHeader({ title, description }: { title: string; description?: string }) {
  const path = usePathname();
  if (STATEMENTS.includes(path)) {
    return (
      <div className="mb-2">
        <div className="-ml-2 -mt-2 flex items-center md:hidden">
          <Back path={path} />
          <span aria-hidden="true" className="text-sm font-bold">
            {title}
          </span>
        </div>
        <div className="flex flex-wrap items-baseline justify-between gap-x-3">
          <h1 className="text-xl font-bold">{title}</h1>
          {description && <p className="text-xs text-content-muted">{description}</p>}
        </div>
      </div>
    );
  }
  const root = TABS.includes(path);
  // The audit starts with its filters on a phone: the tab already says where one is.
  const unsaid = path === "/transactions" ? "max-md:sr-only" : "";
  return (
    <div className="mb-3">
      {/* On a phone this row is the bar of the page: the way back, the title, and the bell that stands at its end. */}
      <div className={unsaid || "flex min-h-11 items-center gap-1 max-md:-mx-3.5 max-md:-mt-4 max-md:min-h-[58px] max-md:border-b max-md:px-2 max-md:pr-14"}>
        {!root && <Back path={path} />}
        <h1 className={`min-w-0 truncate text-xl font-bold ${root ? "max-md:pl-1.5" : ""}`}>{title}</h1>
      </div>
      {description && <p className="mt-1 text-xs text-content-muted max-md:hidden">{description}</p>}
    </div>
  );
}

export function Loading({ label }: { label: string }) {
  return (
    <p role="status" className="card p-8 text-center text-sm text-content-muted">
      {label}…
    </p>
  );
}

export function ErrorAlert({ message }: { message: string }) {
  const said = useSaid();
  return (
    <p role="alert" className="alert-error">
      {said(message)}
    </p>
  );
}
