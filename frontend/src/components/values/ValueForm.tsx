import { useTranslations } from "next-intl";
import { useState } from "react";

import { grouped, ungrouped } from "@/lib/amount";
import type { Valuation } from "@/lib/api/queries";

const BASES: NonNullable<Valuation["basis"]>[] = [
  "market_appraisal",
  "broker_statement",
  "employer_grant_document",
  "bank_statement",
  "government_statement",
  "insurer_statement",
  "self_estimate",
];

interface Props {
  /** What kind of thing the value is of: chosen before, or that of the thing whose page this is. */
  kind: Valuation["kind"];
  /** The kind is one that is owed: what is typed is how much. */
  owed?: boolean;
  /** The currency of the reports: what a value is in unless another one is typed. */
  base: string;
  disabled: boolean;
  /** The thing that a newer value is of, on its own page. */
  of?: { name: string; currency: string };
  onSave: (typed: Omit<Valuation, "id">, saved: () => void) => void;
}

/** The SHA-256 of a file, in hex. A browser works it out only on a page that it reached over https or from itself. */
async function sha256(file: File): Promise<string> {
  const digest = await crypto.subtle.digest("SHA-256", await file.arrayBuffer());
  return Array.from(new Uint8Array(digest), (byte) => byte.toString(16).padStart(2, "0")).join("");
}

/** What a thing is worth on a day, as a person types it. What says so is folded away: most have nothing to say of it.
 * The document itself is not sent. */
export function ValueForm({ kind, owed, base, disabled, of: thing, onSave }: Props) {
  const t = useTranslations("wealth.values");
  const [document, setDocument] = useState<{ sha256?: string; failed?: boolean }>({});
  const [anchor, setAnchor] = useState("");
  return (
    <form
      aria-label={t("add")}
      className="grid grid-cols-1 gap-3 text-sm sm:grid-cols-2"
      onSubmit={(event) => {
        event.preventDefault();
        const form = event.currentTarget;
        const said = Object.fromEntries(new FormData(form)) as Record<string, string>;
        const label = said.source.trim();
        const typed = {
          kind,
          name: thing?.name ?? said.name,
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
        {!thing && (
          <label className="grid grid-cols-1 gap-1 sm:col-span-2">
            <span className="text-xs text-content-muted">{t("name")}</span>
            <input name="name" required maxLength={200} placeholder={t("nameHint")} className="input" />
          </label>
        )}
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t("worthOn")}</span>
          <input type="date" name="day" required className="input" />
        </label>
        <label className="grid grid-cols-1 gap-1">
          <span className="text-xs text-content-muted">{t(owed ? "owedAmount" : "amount")}</span>
          <span className="flex gap-2">
            <input
              name="value"
              aria-label={t(owed ? "owedAmount" : "amount")}
              required
              inputMode="decimal"
              pattern={grouped(4)}
              className="input min-w-0 flex-1"
            />
            <input
              name="currency"
              required
              maxLength={3}
              aria-label={t("currency")}
              defaultValue={thing?.currency ?? base}
              className="input w-20 uppercase"
            />
          </span>
        </label>
        <details className="sm:col-span-2">
          <summary className="cursor-pointer text-content-muted">{t("evidence")}</summary>
          <div className="mt-2 grid grid-cols-1 gap-3 sm:grid-cols-2">
          <label className="grid grid-cols-1 gap-1">
            <span className="text-xs text-content-muted">{t("basis")}</span>
            <select name="basis" className="input">
              <option value="">{t("notSaid")}</option>
              {BASES.map((value) => (
                <option key={value} value={value}>
                  {t(`bases.${value}`)}
                </option>
              ))}
            </select>
          </label>
          <label className="grid grid-cols-1 gap-1">
            <span className="text-xs text-content-muted">{t("note")}</span>
            <input name="note" maxLength={500} className="input" />
          </label>
          <label className="grid grid-cols-1 gap-1">
            <span className="text-xs text-content-muted">{t("source")}</span>
            <input name="source" required={anchor !== ""} maxLength={80} placeholder={t("sourceHint")} className="input" />
          </label>
          <label className="grid grid-cols-1 gap-1">
            <span className="text-xs text-content-muted">{t("anchor")}</span>
            <input
              value={anchor}
              onChange={(event) => setAnchor(event.target.value)}
              maxLength={37}
              placeholder={t("anchorHint")}
              className="input"
            />
          </label>
          <label className="grid grid-cols-1 gap-1 sm:col-span-2">
            <span className="text-xs text-content-muted">{t("document")}</span>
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
            {document.sha256 && <span className="break-all font-mono text-xs">{t("sha", { hash: document.sha256 })}</span>}
            {document.failed && <span className="text-xs text-status-error">{t("shaFailed")}</span>}
          </label>
          </div>
        </details>
        <button type="submit" className="btn-primary sm:col-span-2">
          {t("save")}
        </button>
      </fieldset>
    </form>
  );
}
