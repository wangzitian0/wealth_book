"use client";

// Every row of every statement, under what it is for, whose account it is of, who it is with, the file that lists it
// or whether it counts.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { useAllRows } from "@/lib/api/pages";
import { useFiles, useSettings } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { signed } from "@/lib/format";
import { useNames } from "@/lib/names";

const GROUPINGS = ["category", "account", "counterparty", "source", "state"] as const;
// The order of the groups of the states: what counts first.
const STATES = ["counted", "duplicate", "evidence", "read_wrong", "struck", "pending"] as const;

type Grouping = (typeof GROUPINGS)[number];
type Data = NonNullable<ReturnType<typeof useAllRows>["data"]>;
type State = (typeof STATES)[number];

interface Line {
  row: Data["rows"][number];
  said?: Data["said"][number];
  state: State;
  account: string;
  file: string;
  currency: string;
}

interface Group {
  name: string;
  lines: Line[];
  /** Where the group stands: less is first; groups with the same are told apart by how many rows they have. */
  rank: number;
}

function useGroups(lines: Line[], by: Grouping): Group[] {
  const t = useTranslations("pages.rows");
  const names = useNames();
  function of(line: Line): { name: string; rank: number } {
    const { said } = line;
    if (by === "source") return { name: line.file, rank: 0 };
    if (by === "account") return { name: `${line.account} ${line.currency}`.trim(), rank: 0 };
    if (by === "state") return { name: t(`state.${line.state}`), rank: STATES.indexOf(line.state) };
    if (!said) return { name: t("state.pending"), rank: 2 };
    // Money moved between own accounts is nobody's and for nothing: it is listed after the rest.
    if (said.transfer) return { name: names.category("TRANSFER"), rank: 1 };
    if (by === "counterparty") return { name: said.counterparty || t("noName"), rank: 0 };
    // What a typed note says it was for is said of the note, not of the row.
    return { name: said.typed ? t("typed") : names.category(said.category), rank: 0 };
  }
  const groups = new Map<string, Group>();
  for (const line of lines) {
    const { name, rank } = of(line);
    const group = groups.get(name) ?? { name, rank, lines: [] };
    group.lines.push(line);
    groups.set(name, group);
  }
  return [...groups.values()].sort(
    (a, b) =>
      a.rank - b.rank ||
      (by === "account" || by === "source" ? 0 : b.lines.length - a.lines.length) ||
      a.name.localeCompare(b.name),
  );
}

function Listed({ line }: { line: Line }) {
  const t = useTranslations("pages.rows");
  const dates = useDates();
  const { row, state } = line;
  const counts = state === "counted" || state === "read_wrong" || state === "pending";
  return (
    <li className="px-4 py-2 text-sm">
      <Link href={`/files/${row.file_id}`} className="flex items-start justify-between gap-3">
        <span className="min-w-0 break-words">
          {row.text}
          <span className="block text-xs text-content-muted">
            {[row.date && dates.day(row.date), line.account, line.file].filter(Boolean).join(" · ")}
          </span>
        </span>
        <span className="flex shrink-0 flex-col items-end gap-1">
          {row.amount && row.direction && (
            <span className={`tabular-nums ${counts ? "" : "text-content-muted line-through"}`}>
              {signed(row.direction === "in" ? row.amount : `-${row.amount}`, line.currency)}
            </span>
          )}
          {state !== "counted" && <span className="badge-muted">{t(`state.${state}`)}</span>}
        </span>
      </Link>
    </li>
  );
}

function Grouped({ lines, by }: { lines: Line[]; by: Grouping }) {
  const t = useTranslations("pages.rows");
  return useGroups(lines, by).map((group) => (
    <section key={group.name} aria-label={group.name} className="card">
      <h2 className="flex justify-between gap-3 border-b px-4 py-2 text-sm font-semibold">
        <span className="min-w-0 break-words">{group.name}</span>
        <span className="shrink-0 text-xs font-normal text-content-muted">
          {t("count", { count: group.lines.length })}
        </span>
      </h2>
      <ul className="divide-y">
        {group.lines.map((line) => (
          <Listed key={line.row.id} line={line} />
        ))}
      </ul>
    </section>
  ));
}

export default function RowsPage() {
  const t = useTranslations("pages.rows");
  const all = useAllRows();
  const files = useFiles();
  const base = useSettings().data?.base_currency;
  const [by, setBy] = useState<Grouping>("category");
  const error = all.error ?? files.error;

  function lines({ rows, said, headers }: Data, currency: string): Line[] {
    const known = new Map(said.map((of) => [of.row_id, of]));
    const named = new Map(files.data?.map((of) => [of.id, of.name]));
    const holder = new Map(headers.map((of) => [`${of.file_id} ${of.account_id}`, of.account]));
    return rows
      .map((row) => {
        const of = known.get(row.id);
        return {
          row,
          said: of,
          state: of?.state ?? ("pending" as const),
          account: of?.own_account || holder.get(`${row.file_id} ${row.account_id}`) || "",
          file: named.get(row.file_id) ?? "",
          currency: row.currency ?? currency,
        };
      })
      .sort((a, b) => (b.row.date ?? "").localeCompare(a.row.date ?? ""));
  }

  return (
    <div className="space-y-4">
      <PageHeader title={t("title")} description={t("description")} />
      {error && <ErrorAlert message={error.message} />}
      <div role="group" aria-label={t("groupBy")} className="flex flex-wrap gap-2">
        {GROUPINGS.map((of) => (
          <button
            key={of}
            type="button"
            aria-pressed={by === of}
            className={`${by === of ? "btn-primary" : "btn-secondary"} py-1 text-xs`}
            onClick={() => setBy(of)}
          >
            {t(`by.${of}`)}
          </button>
        ))}
      </div>
      {all.data && files.data && base ? (
        <>
          {all.data.rows.length === 0 && (
            <p className="card p-8 text-center text-sm text-content-muted">{t("empty")}</p>
          )}
          {all.data.rows.length === 5000 && <p className="text-xs text-content-muted">{t("limited", { count: 5000 })}</p>}
          <Grouped lines={lines(all.data, base)} by={by} />
        </>
      ) : (
        !error && <Loading label={t("loading")} />
      )}
    </div>
  );
}
