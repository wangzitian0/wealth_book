"use client";

// The labels of the person: a tree for each group. A new label is asked of the model at once.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { placed } from "@/components/tags/tree";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type Tag, useAddTag, useRemoveTag, useRenameTag, useTags } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

type Open = { add: string | null } | { rename: string } | null;

function NameForm({ label, from = "", busy, onDone, onClose }: {
  label: string;
  from?: string;
  busy: boolean;
  onDone: (name: string) => void;
  onClose: () => void;
}) {
  const t = useTranslations("transactions");
  const [name, setName] = useState(from);
  return (
    <form
      className="flex gap-2 px-3 py-2"
      onSubmit={(event) => {
        event.preventDefault();
        onDone(name.trim());
      }}
    >
      <input
        className="input min-w-0 flex-1"
        aria-label={label}
        maxLength={40}
        required
        autoFocus
        value={name}
        onChange={(event) => setName(event.target.value)}
      />
      <button type="submit" disabled={busy || !name.trim()} className="btn-primary py-1 text-sm">
        {t("common.save")}
      </button>
      <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
        {t("common.cancel")}
      </button>
    </form>
  );
}

export default function TagsPage() {
  const t = useTranslations("transactions");
  const { label } = useNames();
  const tags = useTags();
  const add = useAddTag();
  const rename = useRenameTag();
  const remove = useRemoveTag();
  const [open, setOpen] = useState<Open>(null);
  const busy = add.isPending || rename.isPending || remove.isPending;
  const failed = tags.error ?? add.error ?? rename.error ?? remove.error;
  const close = () => setOpen(null);

  function row(tag: Tag, depth: number) {
    if (open && "rename" in open && open.rename === tag.id) {
      return (
        <NameForm
          label={t("tags.name")}
          from={tag.name}
          busy={busy}
          onDone={(name) => rename.mutate({ id: tag.id, name }, { onSuccess: close })}
          onClose={close}
        />
      );
    }
    return (
      <div className="flex items-center gap-2 px-3 py-2 text-sm" style={{ paddingLeft: `${0.75 + depth}rem` }}>
        <span className="min-w-0 flex-1 break-words">
          {label(tag.name)}
          {tag.asking && <span className="badge-muted ml-2">{t("tags.asking")}</span>}
        </span>
        <span className="tabular-nums text-content-muted">{t("tags.filed", { count: tag.filed })}</span>
        <button type="button" className="btn-secondary py-1 text-xs" aria-label={t("tags.addUnder", { name: label(tag.name) })} onClick={() => setOpen({ add: tag.id })}>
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

  const adding = open && "add" in open ? open.add : undefined;
  return (
    <div className="space-y-4">
      <PageHeader title={t("tags.title")} description={t("tags.description")} />
      {failed && <ErrorAlert message={failed.message} />}
      {!tags.data && !failed && <Loading label={t("common.loading")} />}
      {tags.data
        ?.filter((group) => group.parent_id === null)
        .map((group) => (
          <section key={group.id} aria-label={label(group.name)} className="card divide-y">
            <div className="flex items-center justify-between gap-3 px-3 py-2">
              <h2 className="font-medium">{label(group.name)}</h2>
              <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setOpen({ add: group.id })}>
                {t("tags.newLabel")}
              </button>
            </div>
            {adding === group.id && newUnder(group.id, t("tags.newName"))}
            {placed(tags.data, group.id).map(({ tag, depth }) => (
              <div key={tag.id}>
                {row(tag, depth)}
                {adding === tag.id && newUnder(tag.id, t("tags.newName"))}
              </div>
            ))}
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
    </div>
  );
}
