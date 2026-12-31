// A note or a receipt that no line of a statement stands for: why it is counted nowhere, the lines that it may be, and
// the person's answer.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { NoteLines } from "@/components/books/NoteLines";
import { PaidBy } from "@/components/books/ToConfirm";
import { CorrectionForm } from "@/components/transactions/ChangeForms";
import {
  type ChangeSaid,
  type Transaction,
  useAnswerFile,
  useFileTargets,
  useToConfirm,
  useVoidEntry,
} from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useNames } from "@/lib/names";

interface Props {
  of: Transaction;
  busy: boolean;
  onSay: (said: ChangeSaid) => Promise<boolean>;
}

export function Waiting({ of, busy, onSay }: Props) {
  const t = useTranslations("transactions");
  const dates = useDates();
  const { waiting } = useNames();
  const point = useToConfirm().data?.find((each) => each.transaction_id === of.id);
  const drop = useVoidEntry();
  const accounts = useFileTargets();
  const answer = useAnswerFile();
  const [correcting, setCorrecting] = useState(false);
  const [line] = point?.movements ?? [];
  const noted = of.how === "typed"; // else a receipt
  const answers: [string, ChangeSaid][] = noted
    ? []
    : [
        [t("waiting.strikeReceipt"), { aspect: "void", restore: false }],
        ...(of.waiting === "alike" ? [[t("waiting.another"), { aspect: "alone" }] as [string, ChangeSaid]] : []),
      ];
  return (
    <section aria-label={t("waiting.title")} className="card space-y-2 p-3 text-sm">
      {of.noted && (
        <p className="text-lg tabular-nums text-content-muted">
          {t("waiting.noted", { amount: signed(of.noted.amount, of.noted.currency) })}
        </p>
      )}
      <p className="alert-warning">{waiting(of.waiting)}</p>
      {of.waiting === "account" && point && (
        <PaidBy
          point={point}
          paidFrom={{
            accounts: accounts.data ?? [],
            onPaid: (fileId, account_id) => answer.mutate({ fileId, said: { account_id } }),
          }}
        />
      )}
      {noted && point && <NoteLines point={point} busy={busy} onSay={(said) => void onSay(said)} />}
      {!noted && line && point && (
        <p className="break-words">
          {t("waiting.onStatement", {
            day: dates.day(line.day),
            text: line.text,
            amount: money(line.amount, point.currency!),
          })}
        </p>
      )}
      {correcting && of.noted && (
        <CorrectionForm
          amount={of.noted.amount.replace("-", "")}
          day={of.day}
          busy={busy}
          onSay={onSay}
          onClose={() => setCorrecting(false)}
        />
      )}
      <div className="flex flex-wrap gap-2">
        {answers.map(([label, said], at) => (
          <button
            key={label}
            type="button"
            disabled={busy}
            className={at === 0 ? "btn-primary py-1" : "btn-secondary py-1"}
            onClick={() => void onSay(said)}
          >
            {label}
          </button>
        ))}
        {noted && !correcting && of.noted && (
          <button type="button" className="btn-secondary py-1" onClick={() => setCorrecting(true)}>
            {t("waiting.correct")}
          </button>
        )}
        {noted && (
          <button
            type="button"
            disabled={busy || drop.isPending}
            className="btn-secondary py-1"
            onClick={() => drop.mutate({ id: of.id, reason: t("waiting.dropReason") })}
          >
            {t("waiting.drop")}
          </button>
        )}
      </div>
      {answer.error && <p role="alert">{answer.error.message}</p>}
      {drop.error && <p role="alert">{drop.error.message}</p>}
    </section>
  );
}
