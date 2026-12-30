"use client";

// What needs attention and what is held, as the books say it now: no model writes it. Each card leads to its page, and
// to the chat with a question about it. The cards are those of the app before this one: figures that do not hold
// together, what is open, old prices, what is held, and money without a category.

import Link from "next/link";

import type { Brief } from "@/lib/api/queries";
import { money } from "@/lib/format";
import { iso } from "@/lib/period";

import { says } from "./ToConfirm";

const SUMMARY = "What needs my attention now, and what is the safest next step?";

/** A price is of a week at most: the market is asked for the last close of the week. */
const PRICE_DAYS = 7;

interface Card {
  title: string;
  says: string;
  /** What the card is not to be taken for. */
  limit: string;
  href?: string;
}

/** Why a report package of this year would not be ready: figures that contradict each other, or money in no total. */
function blockers({ held, year }: Brief): string[] {
  const { balance_sheet: sheet, income_statement: income, cash_flow: flow } = year;
  const unrated = [sheet, income, flow, held]
    .flatMap((report) => report.fx_warnings)
    .filter((warning) => warning.type === "missing_fx_rate")
    .map((warning) => `${warning.base_currency} to ${warning.quote_currency}`);
  const found = [];
  if (unrated.length) found.push(`an exchange rate is missing (${[...new Set(unrated)].sort().join(", ")})`);
  if (!sheet.is_balanced) found.push("the balance sheet does not balance");
  if (!flow.cash_bridge.reconciles) found.push("the cash flow does not explain the cash");
  return found;
}

function cardsOf(of: Brief): Card[] {
  const { points, held, quality } = of;
  const cards: Card[] = [];
  const unready = blockers(of);
  if (unready.length) {
    cards.push({
      title: "Package not ready",
      says: `The report package is not ready: ${unready.join("; ")}.`,
      limit: "Do not rely on a report package as complete until this is resolved.",
      href: "/?report=packages",
    });
  }
  const [first] = points;
  if (first) {
    const count = points.length === 1 ? "1 point is open" : `${points.length} points are open`;
    cards.push({
      title: "Needs review",
      says: `${count}. First: ${first.name}: ${says(first)}`,
      limit: "Open points do not stop a report. What no file says is booked and marked to confirm.",
      href: "/to-confirm",
    });
  }
  const { holdings, total, currency } = held;
  const since = new Date();
  since.setDate(since.getDate() - PRICE_DAYS);
  // One without a value is among the open points.
  const old = holdings.filter((each) => each.value !== null && each.price_date < iso(since)).length;
  if (old) {
    cards.push({
      title: "Refresh market data",
      says: `Market prices are out of date for ${old} of your holdings.`,
      limit: "Refresh them before you rely on what the holdings are worth.",
      href: "/portfolio",
    });
  }
  if (holdings.length) {
    cards.push({
      title: "Holdings",
      says: `Securities held: ${holdings.length}. Market value: ${money(total, currency)}.`,
      limit: "What you hold, as the files say it. It is not trading, tax or legal advice.",
      href: "/?report=holdings",
    });
  }
  const unnamed = quality.parts.find((part) => part.part === "categories")?.open ?? 0;
  if (unnamed) {
    cards.push({
      title: "Cash flow",
      says: `${unnamed === 1 ? "1 movement of money has" : `${unnamed} movements of money have`} no category.`,
      limit: "Spending and income by category are not complete while money waits in To confirm.",
      href: "/to-confirm",
    });
  }
  if (!cards.length) {
    cards.push({
      title: "All clear",
      says: "Nothing needs your attention right now.",
      limit: "The assistant only reads your books.",
    });
  }
  return cards;
}

interface Props {
  books: Brief;
  /** Gets the question to write in the chat. */
  onAsk: (question: string) => void;
}

export function AdvisorBrief({ books, onAsk }: Props) {
  const cards = cardsOf(books);

  return (
    <section aria-label="Advisor brief" className="space-y-3">
      <div className="flex items-center justify-between gap-3">
        <h2 className="text-base font-semibold">Advisor brief</h2>
        <button type="button" className="btn-secondary text-sm" onClick={() => onAsk(SUMMARY)}>
          Ask AI
        </button>
      </div>
      <ul className="grid gap-3 md:grid-cols-2">
        {cards.map((card) => (
          <li key={card.title} className="card min-w-0 space-y-2 p-4">
            <h3 className="text-sm font-semibold">{card.title}</h3>
            <p className="break-words text-sm">{card.says}</p>
            <p className="text-xs text-content-muted">{card.limit}</p>
            {card.href && (
              <div className="flex flex-wrap gap-2">
                <Link href={card.href} className="btn-primary text-sm">
                  Open
                </Link>
                <button
                  type="button"
                  className="btn-secondary text-sm"
                  onClick={() => onAsk(`Explain this from my books: ${card.says} What should I do next?`)}
                >
                  Ask about this
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}
