"use client";

// What needs attention and what is held, as the books say it now: no model writes it. Each card leads to its page, and
// to the chat with a question about it. The cards are those of the app before this one: figures that do not hold
// together, what is open, old prices, what is held, and money without a category.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { useSaid } from "@/lib/said";
import type { Brief } from "@/lib/api/queries";
import { money } from "@/lib/format";
import { iso } from "@/lib/period";
import { useToUpload } from "@/lib/coverage";
import { stalePrices, statementsToAdd, todoCount } from "@/lib/todo";

import { useSays } from "./ToConfirm";

/** A price is of a week at most: the market is asked for the last close of the week. */
const PRICE_DAYS = 7;

interface Card {
  title: string;
  says: string;
  /** What the card is not to be taken for. */
  limit: string;
  href?: string;
}

function useCards(of: Brief): Card[] {
  const t = useTranslations("home.brief");
  const toUpload = useToUpload();
  const says = useSays();
  const said = useSaid();
  const { points, covered, held, readiness, quality } = of;
  const cards: Card[] = [];
  // As the server says it of a package of this year so far: no book yet is a draft, and no warning.
  if (readiness.state === "blocked") {
    cards.push({
      title: t("package.title"),
      says: t("package.says", { reasons: readiness.blockers.map((each) => said(each.reason)).join(" ") }),
      limit: t("package.limit"),
      href: "/reports?report=packages",
    });
  }
  // As many as the bell of the page says, and first the one that stands first on the list.
  const open = todoCount(points, covered, held.holdings);
  const statements = statementsToAdd(covered);
  if (open) {
    const [point] = points;
    const first = statements.any
      ? undefined // the line of the missing statements says what they are
      : point
        ? { name: point.name, says: says(point) ?? "" }
        : { name: t("prices.title"), says: t("prices.says", { count: stalePrices(held.holdings).length }) };
    cards.push({
      title: t("review.title"),
      says: first ? t("review.says", { count: open, ...first }) : t("review.saysAlone", { count: open, name: toUpload(statements) }),
      limit: t("review.limit"),
      href: "/todo",
    });
  }
  const { holdings, total, currency } = held;
  const since = new Date();
  since.setDate(since.getDate() - PRICE_DAYS);
  // One without a value is among the open points.
  const old = holdings.filter((each) => each.value !== null && each.price_date < iso(since)).length;
  if (old) {
    cards.push({
      title: t("prices.title"),
      says: t("prices.says", { count: old }),
      limit: t("prices.limit"),
      href: "/portfolio",
    });
  }
  if (holdings.length) {
    cards.push({
      title: t("holdings.title"),
      says: t("holdings.says", { count: holdings.length, value: money(total, currency) }),
      limit: t("holdings.limit"),
      href: "/portfolio",
    });
  }
  const unnamed = quality.parts.find((part) => part.part === "categories")?.open ?? 0;
  if (unnamed) {
    cards.push({
      title: t("cash.title"),
      says: t("cash.says", { count: unnamed }),
      limit: t("cash.limit"),
      href: "/todo",
    });
  }
  if (!cards.length) {
    cards.push({
      title: t("clear.title"),
      says: t("clear.says"),
      limit: t("clear.limit"),
    });
  }
  return cards;
}

interface Props {
  books: Brief;
  /** Sends the question to the chat. */
  onAsk: (question: string) => void;
  disabled: boolean;
}

export function AdvisorBrief({ books, onAsk, disabled }: Props) {
  const t = useTranslations("home.brief");
  const cards = useCards(books);

  return (
    <section aria-label={t("title")}>
      {/* Folded: the bell says what needs doing, and the chat opens on its question box. */}
      <details className="space-y-3">
        <summary className="flex min-h-11 cursor-pointer items-center text-sm font-semibold text-accent">{t("title")}</summary>
        <button type="button" className="btn-secondary text-sm" disabled={disabled} onClick={() => onAsk(t("summary"))}>
          {t("askAi")}
        </button>
        <ul className="grid gap-3 md:grid-cols-2">
          {cards.map((card) => (
            <li key={card.title} className="card min-w-0 space-y-2 p-4">
              <h3 className="text-sm font-semibold">{card.title}</h3>
              <p className="break-words text-sm">{card.says}</p>
              <p className="text-xs text-content-muted">{card.limit}</p>
              {card.href && (
                <div className="flex flex-wrap gap-2">
                  <Link href={card.href} className="btn-primary text-sm">
                    {t("open")}
                  </Link>
                  <button
                    type="button"
                    className="btn-secondary text-sm"
                    disabled={disabled}
                    onClick={() => onAsk(t("explain", { says: card.says }))}
                  >
                    {t("askThis")}
                  </button>
                </div>
              )}
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}
