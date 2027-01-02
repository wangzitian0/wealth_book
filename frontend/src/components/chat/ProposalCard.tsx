// A change that the assistant proposes. Nothing is written until the person confirms it here.

import Link from "next/link";
import { useFormatter, useTranslations } from "next-intl";

import { ErrorAlert } from "@/components/ui";
import { Refused } from "@/lib/api/client";
import {
  type Category,
  type ChangeSaid,
  type Proposal,
  useAnswerProposal,
  useSayOfTransaction,
  useUndoOfTransaction,
} from "@/lib/api/queries";
import { useNames } from "@/lib/names";

type Code = Category["code"];

export function ProposalCard({ of, messageId, number }: { of: Proposal; messageId: string; number: number }) {
  const t = useTranslations("wealth.chat.proposal");
  const { category } = useNames();
  const format = useFormatter();
  const say = useSayOfTransaction(of.transaction_id, { listed: false });
  const undo = useUndoOfTransaction(of.transaction_id, { listed: false });
  const answer = useAnswerProposal(messageId, number);
  // What was answered is kept by the server, and holds what this page just did until it is read again.
  const answered = of.answer ?? answer.variables;
  if (answered === "left") return null;
  // The server gives with each kind of change what it says: a category, words, shares, another or an act to take back.
  const shares = (of.shares ?? []).map((share) => ({ category: share.category as Code, amount: share.amount }));
  const asked = (): string => {
    switch (of.aspect) {
      case "category":
        return t("category", { category: category(of.category as Code) });
      case "remark":
        return t("remark", { text: of.text as string });
      case "split": {
        const parts = shares.map((share) => `${category(share.category)} ${share.amount}`);
        return t("split", { shares: format.list(parts, { type: "conjunction", style: "narrow" }) });
      }
      default:
        return t(of.aspect);
    }
  };
  const said = (): ChangeSaid => {
    switch (of.aspect) {
      case "category":
        return { aspect: "category", category: of.category as Code, row_id: of.row_id, for_payer: false };
      case "split":
        return { aspect: "split", shares, row_id: of.row_id };
      case "merge":
        return { aspect: "merge", other_id: of.other_id as string };
      case "void":
        return { aspect: "void", row_id: of.row_id, restore: false };
      default:
        return { aspect: "remark", kind: "remark", text: of.text as string, row_id: of.row_id };
    }
  };
  const done = { onSuccess: () => answer.mutate("done") };
  const takeBack = (with_later: boolean) =>
    undo.mutate(
      { act: of.act as string, with_later },
      {
        ...done,
        // An undo that would take later changes along is not a failure: the server asks, and the person answers.
        onError: (error) => {
          if (error instanceof Refused && error.status === 409 && window.confirm(error.message)) takeBack(true);
        },
      },
    );
  const confirm = () => (of.aspect === "undo" ? takeBack(false) : say.mutate(said(), done));
  const failed = say.error ?? (undo.error instanceof Refused && undo.error.status === 409 ? null : undo.error);
  const busy = say.isPending || undo.isPending;
  return (
    <section aria-label={t("name")} className="card card-action space-y-2 p-3">
      <p className="font-medium">{asked()}</p>
      <p className="text-xs text-content-muted">{of.about}</p>
      {failed && <ErrorAlert message={failed.message} />}
      {say.isSuccess || undo.isSuccess || answered === "done" ? (
        <p role="status">
          {t("done")}{" "}
          <Link href={`/transactions/${of.transaction_id}`} className="text-accent hover:underline">
            {t("see")}
          </Link>
        </p>
      ) : (
        <div className="flex gap-2">
          <button type="button" disabled={busy} className="btn-primary py-1 text-xs" onClick={confirm}>
            {t("confirm")}
          </button>
          <button type="button" disabled={busy} className="btn-secondary py-1 text-xs" onClick={() => answer.mutate("left")}>
            {t("leave")}
          </button>
        </div>
      )}
    </section>
  );
}
