// The labels of the person: a tree for each group, the labels under a label shut until it is opened. A new label is asked
// of the model at once. A group takes one label of a transaction, or is set to take several: then it only filters.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { NameForm } from "@/components/tags/NameForm";
import { ErrorAlert, Loading } from "@/components/ui";
import { type Tag, useAddTag, useChangeTag, useRemoveTag, useTags } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

type Open = { add: string | null } | { rename: string } | null;

export function LabelTrees() {
  const t = useTranslations("transactions");
  const { label } = useNames();
  const tags = useTags();
  const all = tags.data ?? [];
  const add = useAddTag();
  const change = useChangeTag();
  const remove = useRemoveTag();
  const [open, setOpen] = useState<Open>(null);
  const [unfolded, setUnfolded] = useState<ReadonlySet<string>>(new Set());
  const busy = add.isPending || change.isPending || remove.isPending;
  const failed = tags.error ?? add.error ?? change.error ?? remove.error;
  const close = () => setOpen(null);
  const unfold = (id: string, to: boolean) =>
    setUnfolded((before) => new Set(to ? [...before, id] : [...before].filter((of) => of !== id)));
  const under = (id: string) => all.filter((of) => of.parent_id === id);

  function row(tag: Tag, depth: number) {
    if (open && "rename" in open && open.rename === tag.id) {
      return (
        <NameForm
          label={t("tags.name")}
          from={tag.name}
          busy={busy}
          onDone={(name) => change.mutate({ id: tag.id, name }, { onSuccess: close })}
          onClose={close}
        />
      );
    }
    return (
      <div className="flex items-center gap-2 px-3 py-2 text-sm" style={{ paddingLeft: `${0.75 + depth}rem` }}>
        {under(tag.id).length > 0 ? (
          <button
            type="button"
            aria-expanded={unfolded.has(tag.id)}
            className="min-w-0 flex-1 break-words text-left"
            onClick={() => unfold(tag.id, !unfolded.has(tag.id))}
          >
            <span aria-hidden="true" className="mr-1.5 inline-block w-3 text-content-muted">
              {unfolded.has(tag.id) ? "▾" : "▸"}
            </span>
            {label(tag.name)}
          </button>
        ) : (
          <span className="min-w-0 flex-1 break-words">
            <span aria-hidden="true" className="mr-1.5 inline-block w-3" />
            {label(tag.name)}
            {tag.asking && <span className="badge-muted ml-2">{t("tags.asking")}</span>}
          </span>
        )}
        <span className="tabular-nums text-content-muted">{t("tags.filed", { count: tag.filed })}</span>
        <button type="button" className="btn-secondary py-1 text-xs" aria-label={t("tags.addUnder", { name: label(tag.name) })} onClick={() => { unfold(tag.id, true); setOpen({ add: tag.id }); }}>
          ＋
        </button>
        <button type="button" className="btn-secondary py-1 text-xs" aria-label={t("tags.renameNamed", { name: label(tag.name) })} onClick={() => setOpen({ rename: tag.id })}>
          {t("tags.rename")}
        </button>
        {!tag.built_in && (
          <button
            type="button"
            disabled={busy}
            className="btn-secondary py-1 text-xs"
            aria-label={t("tags.deleteNamed", { name: label(tag.name) })}
            onClick={() => remove.mutate(tag.id)}
          >
            {t("tags.delete")}
          </button>
        )}
      </div>
    );
  }

  function newUnder(parentId: string | null, field: string) {
    return (
      <NameForm
        label={field}
        busy={busy}
        onDone={(name) => add.mutate({ name, parent_id: parentId }, { onSuccess: close })}
        onClose={close}
      />
    );
  }

  function branch(tag: Tag, depth: number): React.ReactNode {
    return (
      <div key={tag.id}>
        {row(tag, depth)}
        {adding === tag.id && newUnder(tag.id, t("tags.newName"))}
        {unfolded.has(tag.id) && under(tag.id).map((each) => branch(each, depth + 1))}
      </div>
    );
  }

  const adding = open && "add" in open ? open.add : undefined;
  return (
    <section aria-label={t("tags.title")} className="space-y-4">
      <div>
        <h2 className="text-lg font-medium">{t("tags.title")}</h2>
        <p className="text-sm text-content-muted">{t("tags.description")}</p>
      </div>
      {failed && <ErrorAlert message={failed.message} />}
      {!tags.data && !failed && <Loading label={t("common.loading")} />}
      {tags.data
        ?.filter((group) => group.parent_id === null)
        .map((group) => (
          <section key={group.id} aria-label={label(group.name)} className="card divide-y">
            <div className="space-y-1 px-3 py-2">
              <div className="flex items-center justify-between gap-3">
                <h3 className="font-medium">{label(group.name)}</h3>
                <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setOpen({ add: group.id })}>
                  {t("tags.newLabel")}
                </button>
              </div>
              {!group.keeps_one && (
                <label className="flex items-center gap-2 text-sm">
                  <input
                    type="checkbox"
                    checked={group.several}
                    disabled={busy}
                    onChange={(event) => change.mutate({ id: group.id, several: event.target.checked })}
                  />
                  {t("tags.several")}
                </label>
              )}
              {group.several && <p className="text-xs text-content-muted">{t("tags.severalHelp")}</p>}
            </div>
            {adding === group.id && newUnder(group.id, t("tags.newName"))}
            {under(group.id).map((tag) => branch(tag, 0))}
          </section>
        ))}
      {tags.data &&
        (adding === null ? (
          <div className="card">{newUnder(null, t("tags.newGroupName"))}</div>
        ) : (
          <button type="button" className="btn-secondary" onClick={() => setOpen({ add: null })}>
            {t("tags.newGroup")}
          </button>
        ))}
    </section>
  );
}
