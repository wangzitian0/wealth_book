// The list of the pages under More: a card of rows, each a title with a line under it, a value at the right and, where
// it opens something, a chevron.

import { ChevronRight } from "lucide-react";
import Link from "next/link";

interface Props {
  title: React.ReactNode;
  sub?: React.ReactNode;
  value?: React.ReactNode;
  tag?: React.ReactNode;
  /** What the row opens: a page, or what a button does. A row with neither is only shown. */
  href?: string;
  onClick?: () => void;
  "aria-label"?: string;
  /** A row that turns something on and off says so, and how it stands. */
  checked?: boolean;
  disabled?: boolean;
  /** A file that the row fetches; its address is `href`. */
  download?: boolean;
}

const ROW = "flex w-full min-h-[54px] items-center gap-2.5 px-3.5 py-2 text-left";

export function Item(props: Props) {
  const { title, sub, value, tag, href, onClick, "aria-label": label, checked, disabled, download } = props;
  const inside = (
    <>
      <span className="min-w-0 flex-1">
        <span className="block break-words">{title}</span>
        {sub && <span className="block text-xs text-content-muted">{sub}</span>}
      </span>
      {tag}
      {value !== undefined && <span className="shrink-0 text-right font-semibold tabular-nums">{value}</span>}
      {(href || onClick) && <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-content-faint" />}
    </>
  );
  if (href && download) {
    return (
      <a href={href} download aria-label={label} className={`${ROW} hover:bg-surface-muted`}>
        {inside}
      </a>
    );
  }
  if (href) {
    return (
      <Link href={href} aria-label={label} className={`${ROW} hover:bg-surface-muted`}>
        {inside}
      </Link>
    );
  }
  if (onClick) {
    return (
      <button
        type="button"
        role={checked === undefined ? undefined : "switch"}
        aria-checked={checked}
        disabled={disabled}
        onClick={onClick}
        aria-label={label}
        className={`${ROW} hover:bg-surface-muted disabled:opacity-50`}
      >
        {inside}
      </button>
    );
  }
  return <div className={ROW}>{inside}</div>;
}

/** The name of a group of rows, above its card. */
export function Heading({ children }: { children: React.ReactNode }) {
  return <h2 className="mx-1 mt-2 text-[13px] font-semibold text-content-muted">{children}</h2>;
}
