"use client";

// What needs attention and what is held, as the books say it now: no model writes it. Each card leads to its page, and
// to the chat with a question about it.

import Link from "next/link";

import type { Holdings, Point } from "@/lib/api/queries";
import { money } from "@/lib/format";

import { says } from "./ToConfirm";

const SUMMARY = "What needs my attention now, and what is the safest next step?";

interface Card {
  title: string;
  says: string;
  /** What the card is not to be taken for. */
  limit: string;
  href?: string;
}

interface Props {
  points: Point[];
  /** The holdings of today. */
  held: Holdings;
  /** Gets the question to write in the chat. */
  onAsk: (question: string) => void;
}

export function AdvisorBrief({ points, held, onAsk }: Props) {
  const cards: Card[] = [];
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
  if (holdings.length) {
    cards.push({
      title: "Holdings",
      says: `Securities held: ${holdings.length}. Market value: ${money(total, currency)}.`,
      limit: "What you hold, as the files say it. It is not trading, tax or legal advice.",
      href: "/?report=holdings",
    });
  }
  if (!cards.length) {
    cards.push({
      title: "All clear",
      says: "Nothing needs your attention right now.",
      limit: "The assistant only reads your books.",
    });
  }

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
