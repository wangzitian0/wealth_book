// What a file says, account by account: whose it is, the days that it shows, what it prints and its lines.

import type { FileHeader, FileState, SourceRow } from "@/lib/api/queries";
import { day, money, plain } from "@/lib/format";

const BALANCES = {
  opening: "Opening balance",
  closing: "Closing balance",
  ledger: "Ledger balance",
  available: "Available balance",
};

function period({ start, end }: FileHeader) {
  if (!start || !end) return "No day is printed";
  return start === end ? day(start) : `${day(start)} – ${day(end)}`;
}

/** Whether the rows lead from the printed opening balance to the printed closing one, in words. */
function Reaches({ header, base }: { header: FileHeader; base: string }) {
  if (header.checks.length === 0) {
    return (
      <p className="text-content-muted">
        The file does not print both an opening and a closing balance, so its rows are not checked against them.
      </p>
    );
  }
  return header.checks.map((check) => {
    const currency = check.currency ?? base;
    return Number(check.difference) === 0 ? (
      <p key={currency}>The rows reach the printed closing balance in {currency}.</p>
    ) : (
      <p key={currency} className="text-status-warning">
        The rows do not reach the printed closing balance: they differ by{" "}
        {money(check.difference.replace("-", ""), currency)}.
      </p>
    );
  });
}

function Rows({ rows, base }: { rows: SourceRow[]; base: string }) {
  if (rows.length === 0) return <p className="text-content-muted">No rows.</p>;
  return (
    <ul aria-label="Rows" className="divide-y">
      {rows.map((row) => {
        const currency = row.currency ?? base;
        return (
          <li key={row.id} className="flex items-start justify-between gap-3 py-2">
            <span className="min-w-0 break-words">
              {row.text}
              <span className="block text-xs text-content-muted">{row.date ? day(row.date) : "No date"}</span>
            </span>
            <span className="shrink-0 text-right tabular-nums">
              {row.amount && row.direction
                ? `${row.direction === "in" ? "In" : "Out"} ${money(row.amount, currency)}`
                : "No amount"}
              {row.balance_after && (
                <span className="block text-xs text-content-muted">Balance {money(row.balance_after, currency)}</span>
              )}
            </span>
          </li>
        );
      })}
    </ul>
  );
}

function Listed({ listed, base }: { listed: NonNullable<FileHeader["listed"]>; base: string }) {
  return (
    <div>
      <h3 className="font-medium">Holdings{listed.on ? ` on ${day(listed.on)}` : ""}</h3>
      {listed.holdings.length === 0 && <p className="text-content-muted">Nothing is held.</p>}
      <ul aria-label="Holdings listed" className="divide-y">
        {listed.holdings.map((of) => (
          <li key={of.position} className="flex items-start justify-between gap-3 py-2">
            <span className="min-w-0 break-words">
              {[of.symbol, of.name, of.units && `${plain(of.units)} units`].filter(Boolean).join(" · ")}
            </span>
            <span className="shrink-0 tabular-nums">
              {of.value ? money(of.value, of.currency ?? base) : "No value"}
            </span>
          </li>
        ))}
      </ul>
    </div>
  );
}

interface Props {
  headers: FileHeader[];
  rows: SourceRow[];
  base: string;
  stage: FileState["stage"];
}

export function Reading({ headers, rows, base, stage }: Props) {
  if (headers.length === 0) {
    return stage === "failed" ? null : <p className="card p-4 text-sm text-content-muted">Nothing is read yet.</p>;
  }
  return headers.map((header) => {
    const name = [header.institution ?? "No institution named", header.account].filter(Boolean).join(" · ");
    return (
      <section key={header.account_id} aria-label={name} className="card space-y-3 p-4 text-sm">
        <h2 className="font-semibold">
          {name}
          {header.card && <span className="badge-muted ml-2">Card</span>}
        </h2>
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1">
          <dt className="text-content-muted">Period</dt>
          <dd>{period(header)}</dd>
          <dt className="text-content-muted">Account of your books</dt>
          <dd className="break-words">{header.book_account ?? "Not in the books yet"}</dd>
          {header.balances.map((balance, at) => (
            <div key={at} className="contents">
              <dt className="text-content-muted">{BALANCES[balance.kind]}</dt>
              <dd className="tabular-nums">
                {money(balance.amount, balance.currency ?? base)}
                {balance.on && <span className="text-content-muted"> on {day(balance.on)}</span>}
              </dd>
            </div>
          ))}
        </dl>
        <Reaches header={header} base={base} />
        {header.listed && <Listed listed={header.listed} base={base} />}
        <Rows rows={rows.filter((row) => row.account_id === header.account_id)} base={base} />
      </section>
    );
  });
}
