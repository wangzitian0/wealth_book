import { useState } from "react";

import { grouped, ungrouped } from "@/lib/amount";
import type { Valuations, Valuation } from "@/lib/api/queries";

const BASES: [NonNullable<Valuation["basis"]>, string][] = [
  ["market_appraisal", "Market appraisal"],
  ["broker_statement", "Broker statement"],
  ["employer_grant_document", "Employer grant document"],
  ["bank_statement", "Bank statement"],
  ["government_statement", "Government statement"],
  ["insurer_statement", "Insurer statement"],
  ["self_estimate", "Own estimate"],
];

interface Props {
  kinds: Valuations["kinds"];
  /** The currency of the reports: what a value is in unless another one is typed. */
  base: string;
  disabled: boolean;
  onSave: (typed: Omit<Valuation, "id">, saved: () => void) => void;
}

/** The SHA-256 of a file, in hex. A browser works it out only on a page that it reached over https or from itself. */
async function sha256(file: File): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** What a thing is worth on a day, as a person types it, with what says so. The document itself is not sent. */
export function ValueForm({ kinds, base, disabled, onSave }: Props) {
  const [document, setDocument] = useState<{ sha256?: string; failed?: boolean }>({});
  const [anchor, setAnchor] = useState("");
  return (
    <form
      aria-label="Add a value"
      className="card grid grid-cols-1 gap-3 p-4 text-sm sm:grid-cols-2"
      onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const said = Object.fromEntries(new FormData(form)) as Record<string, string>;
        const label = said.source.trim();
        const typed = {
          kind: said.kind as Valuation["kind"],
          name: said.name,
          day: said.day,
          value: ungrouped(said.value),
          currency: said.currency.toUpperCase(),
          basis: (said.basis || null) as Valuation["basis"],
          note: said.note || null,
          source: label && anchor.trim() ? `${label} (${anchor.trim()})` : label || null,
          evidence_sha256: document.sha256 ?? null,
        };
        onSave(typed, () => {
          form.reset();
          setDocument({});
          setAnchor("");
        });
      }}
    >
      {/* Locked while it is saved: the reset that follows must not clear what is typed meanwhile. */}
      <fieldset disabled={disabled} className="contents">
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Kind</span>
          <select name="kind" required className="input">
            {kinds.map((of) => (
              <option key={of.kind} value={of.kind}>
                {of.label}
                {of.liquidity === "restricted" ? " (restricted)" : of.liquidity === "liability" ? " (owed)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Name</span>
          <input name="name" required maxLength={200} placeholder="Which thing it is" className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Worth on</span>
          <input type="date" name="day" required className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Value or amount owed (0: it is gone)</span>
          <span className="flex gap-2">
            <input
              name="value"
              required
              inputMode="decimal"
              pattern={grouped(4)}
              className="input min-w-0 flex-1"
            />
            <input
              name="currency"
              required
              maxLength={3}
              aria-label="Currency"
              defaultValue={base}
              className="input w-20 uppercase"
            />
          </span>
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Worked out from</span>
          <select name="basis" className="input">
            <option value="">Not said</option>
            {BASES.map(([value, label]) => (
              <option key={value} value={value}>
                {label}
              </option>
            ))}
          </select>
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Note</span>
          <input name="note" maxLength={500} className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Source</span>
          <input name="source" required={anchor !== ""} maxLength={80} placeholder="Who or what says it" className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">Where in the source</span>
          <input
            value={anchor}
            onChange={(event) => setAnchor(event.target.value)}
            maxLength={37}
            placeholder="Page, line or file name"
            className="input"
          />
        </label>
        <label className="grid grid-cols-1 gap-1 sm:col-span-2">
          <span className="text-xs text-content-muted">Document (only its SHA-256 is kept)</span>
          <input
            type="file"
            accept="application/pdf,image/*"
            className="input"
            onChange={async (event) => {
              const file = event.target.files?.[0];
              if (!file) return setDocument({});
              setAnchor((said) => said || file.name.slice(0, 37));
              try {
                setDocument({ sha256: await sha256(file) });
              } catch {
                setDocument({ failed: true });
              }
            }}
          />
          {document.sha256 && <span className="break-all font-mono text-xs">SHA-256: {document.sha256}</span>}
          {document.failed && (
            <span className="text-xs text-status-error">This page cannot work out the SHA-256: open it over https.</span>
          )}
        </label>
        <button type="submit" className="btn-primary sm:col-span-2">
          Save value
        </button>
      </fieldset>
    </form>
  );
}
