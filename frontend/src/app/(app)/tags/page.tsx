"use client";

// The labels of the person: a tree for each group. A new label is asked of the model at once.

import { useState } from "react";

import { placed } from "@/components/tags/tree";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import { type Tag, useAddTag, useRemoveTag, useRenameTag, useTags } from "@/lib/api/queries";

type Open = { add: string | null } | { rename: string } | null;

function NameForm({ label, from = "", busy, onDone, onClose }: {
  label: string;
  from?: string;
  busy: boolean;
  onDone: (name: string) => void;
  onClose: () => void;
}) {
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
        保存
      </button>
      <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
        取消
      </button>
    </form>
  );
}

export default function TagsPage() {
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
          label="标签名"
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
          {tag.name}
          {tag.asking && <span className="badge-muted ml-2">模型归类中…</span>}
        </span>
        <span className="tabular-nums text-content-muted">{tag.filed} 笔</span>
        <button type="button" className="btn-secondary py-1 text-xs" aria-label={`在「${tag.name}」下新建`} onClick={() => setOpen({ add: tag.id })}>
          ＋
        </button>
        <button type="button" className="btn-secondary py-1 text-xs" aria-label={`改名「${tag.name}」`} onClick={() => setOpen({ rename: tag.id })}>
          改名
        </button>
        {!tag.built_in && (
          <button
            type="button"
            disabled={busy}
            className="btn-secondary py-1 text-xs"
            aria-label={`删除「${tag.name}」`}
            onClick={() => remove.mutate(tag.id)}
          >
            删除
          </button>
        )}
      </div>
    );
  }

  function newUnder(parentId: string | null, label: string) {
    return (
      <NameForm
        label={label}
        busy={busy}
        onDone={(name) => add.mutate({ name, parent_id: parentId }, { onSuccess: close })}
        onClose={close}
      />
    );
  }

  const adding = open && "add" in open ? open.add : undefined;
  return (
    <div className="space-y-4">
      <PageHeader title="标签" description="每组里一笔交易打一个标签。新标签由模型判断哪些收付款方合适，你改过的以你为准。" />
      {failed && <ErrorAlert message={failed.message} />}
      {!tags.data && !failed && <Loading label="正在读取" />}
      {tags.data
        ?.filter((group) => group.parent_id === null)
        .map((group) => (
          <section key={group.id} aria-label={group.name} className="card divide-y">
            <div className="flex items-center justify-between gap-3 px-3 py-2">
              <h2 className="font-medium">{group.name}</h2>
              <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setOpen({ add: group.id })}>
                新标签
              </button>
            </div>
            {adding === group.id && newUnder(group.id, "新标签名")}
            {placed(tags.data, group.id).map(({ tag, depth }) => (
              <div key={tag.id}>
                {row(tag, depth)}
                {adding === tag.id && newUnder(tag.id, "新标签名")}
              </div>
            ))}
          </section>
        ))}
      {tags.data &&
        (adding === null ? (
          <div className="card">{newUnder(null, "新分组名")}</div>
        ) : (
          <button type="button" className="btn-secondary" onClick={() => setOpen({ add: null })}>
            新分组
          </button>
        ))}
    </div>
  );
}
