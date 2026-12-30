// The rows of one account of a file, each with what the books say of it: its category, the other side of a transfer
// and what a person said. Each is corrected where it stands, and a word is given as soon as it is chosen.

import Link from "next/link";
import { useState } from "react";

import { CategoryChoice } from "@/components/books/ToConfirm";
import type { BookRow, Category, SourceRow, Word } from "@/lib/api/queries";
import { day, money } from "@/lib/format";

/** What a person does with a row. */
export interface RowActions {
  categories: Category[];
  disabled: boolean;
  onSay: (words: Word[]) => void;
  /** Ask the chat about a row. */
  onAsk: (question: string) => void;
}

/** Nobody knows what the money was, and a person can say. */
const toConfirm = (book?: BookRow) => book?.category === "TO_CONFIRM" && !book.transfer && !book.typed;

interface RowProps extends RowActions {
  row: SourceRow;
  book?: BookRow;
  currency: string;
  onlyThis: boolean;
}

function Row({ row, book, currency, onlyThis, categories, disabled, onSay, onAsk }: RowProps) {
  const [named, setNamed] = useState<string | null>(null);
  const moved = row.amount && row.direction ? money(row.amount, currency) : null;
  const name = row.date ? `${row.text} on ${day(row.date)}` : row.text;
  // A transfer is spoken of by itself: another row of the same payer can be something else.
  const single = Boolean(book && (onlyThis || book.single || book.transfer));
  const say = (category: string | null, account: string | null) =>
    onSay([{ row_id: row.id, category: category as Word["category"], for_payer: !single, account }]);
  const way = row.direction === "in" ? "received" : "paid";

  return (
    <li className="space-y-1 py-2">
      <div className="flex items-start justify-between gap-3">
        <span className="min-w-0 break-words">
          {row.text}
          <span className="block text-xs text-content-muted">{row.date ? day(row.date) : "No date"}</span>
        </span>
        <span className="shrink-0 text-right tabular-nums">
          {moved ? `${row.direction === "in" ? "In" : "Out"} ${moved}` : "No amount"}
          {row.balance_after && (
            <span className="block text-xs text-content-muted">Balance {money(row.balance_after, currency)}</span>
          )}
        </span>
      </div>
      {book?.transfer && (
        <p className="text-xs">
          <Link href={`/files/${book.transfer.file_id}`} className="text-accent hover:underline">
            Between your own accounts: {book.transfer.account}, {day(book.transfer.day)}
          </Link>
        </p>
      )}
      {book?.typed && (
        <p className="text-xs text-content-muted">
          An entry of the <Link href="/journal" className="text-accent hover:underline">journal</Link> stands for it.
        </p>
      )}
      {book && !book.typed && (
        <div className="flex flex-wrap items-center gap-2">
          <CategoryChoice
            label={`Category of ${name}`}
            about={name}
            moneyIn={row.direction === "in"}
            value={book.category}
            account={named ?? book.account ?? ""}
            byPerson={book.by_person && book.single === single}
            categories={categories}
            disabled={disabled}
            unsaid={book.transfer ? "Own transfer" : undefined}
            onChoose={(category) => say(category, category === book.category ? book.account : null)}
            onName={setNamed}
            onNamed={() => {
              if (named !== null && named.trim() !== (book.account ?? "")) say(book.category, named.trim() || null);
            }}
          />
          {book.by_person && (
            <span className="badge-success">
              {book.single ? "You said, for this row" : "You said, for all from this payer"}
            </span>
          )}
          {moved && (
            <button
              type="button"
              className="text-xs text-accent"
              aria-label={`Ask about ${name}`}
              onClick={() => onAsk(`What was "${row.text}", ${moved} ${way}? Which category fits it?`)}
            >
              Ask
            </button>
          )}
        </div>
      )}
    </li>
  );
}

interface Props extends RowActions {
  rows: SourceRow[];
  books: BookRow[];
  base: string;
}

/** What nobody knows comes first. */
export function BookRows({ rows, books, base, ...actions }: Props) {
  const [onlyThis, setOnlyThis] = useState(false);
  if (rows.length === 0) return <p className="text-content-muted">No rows.</p>;
  const of = new Map(books.map((book) => [book.row_id, book]));
  const unknown = rows.filter((row) => toConfirm(of.get(row.id)));
  return (
    <div>
      <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
        <label className="inline-flex items-center gap-1.5 text-content-muted">
          <input type="checkbox" checked={onlyThis} onChange={(event) => setOnlyThis(event.target.checked)} />
          Change one row only
        </label>
        {unknown.length > 0 && (
          <Link href="/to-confirm" className="badge-warning">
            {unknown.length} to confirm · shown first
          </Link>
        )}
      </div>
      <ul aria-label="Rows" className="divide-y">
        {[...unknown, ...rows.filter((row) => !unknown.includes(row))].map((row) => {
          const book = of.get(row.id);
          return (
            <Row
              // A new answer of the server replaces what was written in the field.
              key={`${row.id} ${book?.category} ${book?.account}`}
              row={row}
              book={book}
              currency={row.currency ?? base}
              onlyThis={onlyThis}
              {...actions}
            />
          );
        })}
      </ul>
    </div>
  );
}
