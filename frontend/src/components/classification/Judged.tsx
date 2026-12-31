// What the model moved to other labels, after a new label or a changed category, each with a way to take it back.

import { useTranslations } from "next-intl";

import { ErrorAlert } from "@/components/ui";
import { useTags, useUndoJudged } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

export function Judged() {
  const t = useTranslations("transactions.classification");
  const { label } = useNames();
  const tags = useTags();
  const undo = useUndoJudged();
  const names = new Map((tags.data ?? []).map((tag) => [tag.id, label(tag.name)]));
  const failed = tags.error ?? undo.error;
  if (!failed && !tags.judging && tags.judged.length === 0) return null;
  return (
    <section aria-label={t("judged")} className="card divide-y">
      {failed && <ErrorAlert message={failed.message} />}
      {tags.judging && (
        <p role="status" className="px-3 py-2 text-sm text-content-muted">
          {t("judging")}
        </p>
      )}
      {tags.judged.map((run) => {
        const name = run.tag_id ? names.get(run.tag_id) : undefined;
        return (
          <div key={run.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
            <span className="min-w-0 break-words">
              {name ? t("movedTo", { count: run.moved, name }) : t("moved", { count: run.moved })}
            </span>
            <button type="button" disabled={undo.isPending} className="btn-secondary py-1 text-xs" onClick={() => undo.mutate(run.id)}>
              {t("undo")}
            </button>
          </div>
        );
      })}
    </section>
  );
}
