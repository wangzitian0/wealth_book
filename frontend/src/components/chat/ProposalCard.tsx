// A change that the assistant proposes. Nothing is written until the person confirms it here.

import Link from "next/link";
import { useTranslations } from "next-intl";

import { ErrorAlert } from "@/components/ui";
import { type Category, type Proposal, useAnswerProposal, useSayOfTransaction } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

export function ProposalCard({ of, messageId, number }: { of: Proposal; messageId: string; number: number }) {
  const t = useTranslations("wealth.chat.proposal");
  const { category } = useNames();
  const say = useSayOfTransaction(of.transaction_id);
  const answer = useAnswerProposal(messageId, number);
  // What was answered is kept by the server, and holds what this page just did until it is read again.
  const answered = of.answer ?? answer.variables;
  if (answered === "left") return null;
  // The server gives a category with a change of category, and words with a remark.
  const code = of.category as Category["code"];
  const text = of.text as string;
  const confirm = () =>
    say.mutate(
      of.aspect === "category"
        ? { aspect: "category", category: code, row_id: of.row_id, for_payer: false }
        : { aspect: "remark", kind: "remark", text, row_id: of.row_id },
      { onSuccess: () => answer.mutate("done") },
    );
  return (
    <section aria-label={t("name")} className="mt-3 space-y-2 rounded-md border p-3">
      <p className="font-medium">
        {of.aspect === "category" ? t("category", { category: category(code) }) : t("remark", { text })}
      </p>
      <p className="text-xs text-content-muted">{of.about}</p>
      {say.error && <ErrorAlert message={say.error.message} />}
      {say.isSuccess || answered === "done" ? (
        <p role="status">
          {t("done")}{" "}
          <Link href={`/transactions/${of.transaction_id}`} className="text-accent hover:underline">
            {t("see")}
          </Link>
        </p>
      ) : (
        <div className="flex gap-2">
          <button type="button" disabled={say.isPending} className="btn-primary py-1 text-xs" onClick={confirm}>
            {t("confirm")}
          </button>
          <button type="button" disabled={say.isPending} className="btn-secondary py-1 text-xs" onClick={() => answer.mutate("left")}>
            {t("leave")}
          </button>
        </div>
      )}
    </section>
  );
}
