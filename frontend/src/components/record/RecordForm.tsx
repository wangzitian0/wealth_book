"use client";

// Record one: money that left or reached an account, as a person remembers it. It is kept as a note, by the one booking
// of notes, and the server says beforehand what that will do with it.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { Chips } from "@/components/Chips";
import { useAccountLabel } from "@/components/journal/accountLabel";
import { type PickNode, PickTree } from "@/components/PickTree";
import { useNodeName } from "@/components/statements/Frame";
import { ErrorAlert, Loading } from "@/components/ui";
import { grouped, ungrouped } from "@/lib/amount";
import { type Tried, useForeseen, useRecord } from "@/lib/api/pages";
import { useCategories, useCategoryTree, useFileTargets, useTags } from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useNames } from "@/lib/names";
import { today } from "@/lib/period";
import { useStill } from "@/lib/still";

const WAYS = ["out", "in", "transfer"] as const;

type Way = (typeof WAYS)[number];

const AMOUNT = new RegExp(`^(${grouped(2)})$`);

// Accounts that hold something other than money: a record is never paid from them.
const NOT_MONEY = new Set([
  "investment",
  "fund",
  "restricted_compensation",
  "property",
  "investment_property",
  "retirement_and_insurance",
  "receivable",
  "other_asset",
  "tax_receivable",
  "loan",
  "mortgage",
]);

/** What the books would make of it, said before it is saved. */
export function Preview({ tried }: { tried: Tried }) {
  const t = useTranslations("pages.record");
  const dates = useDates();
  const { data, error } = useForeseen(tried);
  function text() {
    if (!data) return t("looking");
    const line = data.line && {
      day: dates.day(data.line.day),
      text: data.line.text,
      amount: money(data.line.amount, data.line.currency),
      file: data.line.file_name,
    };
    if (data.outcome === "line" && line) return t("line", line);
    if (data.outcome === "waits") return data.why === "alike" && line ? t("alike", line) : t("covered");
    return t("counted");
  }
  return (
    <section aria-label={t("preview")} className="rounded-md bg-surface-muted p-3 text-sm">
      <p className="font-medium">{t("preview")}</p>
      {error ? <ErrorAlert message={error.message} /> : <p className="mt-1 break-words">{text()}</p>}
    </section>
  );
}

/** Money paid, got or moved between own accounts. The amount, the way and the account are all that it asks: today is
 * filled in, and the rest is behind "More details". */
export function RecordForm({ onRecorded, onLeave }: { onRecorded: (id: string) => void; onLeave?: () => void }) {
  const accountLabel = useAccountLabel();
  const t = useTranslations("pages.record");
  const names = useNames();
  const targets = useFileTargets();
  const accounts = { ...targets, data: targets.data?.filter((of) => !NOT_MONEY.has(of.nature ?? "")) };
  const tree = useCategoryTree();
  const nodeName = useNodeName();
  const categories = useCategories();
  const tags = useTags();
  const record = useRecord();
  const [way, setWay] = useState<Way>("out");
  const [day, setDay] = useState(today);
  const [monthOnly, setMonthOnly] = useState(false);
  const [amount, setAmount] = useState("");
  const [account, setAccount] = useState("");
  const [to, setTo] = useState("");
  const [description, setDescription] = useState("");
  const [payer, setPayer] = useState("");
  const [payee, setPayee] = useState("");
  const [category, setCategory] = useState("");
  const [open, setOpen] = useState("");
  const [labels, setLabels] = useState<Record<string, string>>({});

  const value = ungrouped(amount);
  const transfer = way === "transfer";
  // A transfer is between two accounts of one currency.
  const from = accounts.data?.find((of) => of.id === account);
  const others = accounts.data?.filter((of) => of.id !== account && of.currency === from?.currency) ?? [];
  const other = others.find((of) => of.id === to)?.id ?? "";
  const whole = day && account && (!transfer || other) && AMOUNT.test(amount) && /[1-9]/.test(value);
  const lines: Tried["lines"] = [
    { account_id: account, direction: way === "in" ? "debit" : "credit", amount: value },
    { account_id: transfer ? other : null, direction: way === "in" ? "credit" : "debit", amount: value },
  ];
  const tried = useStill<Tried | undefined>(whole ? { day, month_only: monthOnly, lines } : undefined);

  const failed = accounts.error ?? categories.error ?? tags.error;
  if (failed) return <ErrorAlert message={failed.message} />;
  if (!accounts.data) return <Loading label={t("loading")} />;
  if (accounts.data.length === 0) return <p className="card p-4 text-sm text-content-muted">{t("noAccount")}</p>;

  const offered = transfer ? [] : (categories.data ?? []).filter((of) => of.side === way || of.side === "either");
  // The categories under the names of the upper levels that the chosen standard puts them in.
  const nodes = tree.data ?? [];
  const byRef = new Map(nodes.map((node) => [node.ref, node]));
  const branches = new Map<string, PickNode>();
  for (const of of offered) {
    const parent = byRef.get(nodes.find((node) => node.kind === "category" && node.label === of.code)?.parent ?? "");
    const upper = parent?.kind === "upper" ? parent : undefined;
    const key = upper?.ref ?? "";
    const branch = branches.get(key) ?? { key, name: upper ? nodeName(upper) : t("outside"), heading: true, kids: [] };
    branch.kids!.push({ key: of.code, name: names.category(of.code) });
    branches.set(key, branch);
  }
  const below = (id: string): PickNode[] =>
    (tags.data ?? [])
      .filter((of) => of.parent_id === id)
      .map((of) => ({ key: of.id, name: names.label(of.name), kids: below(of.id) }));
  const groups = (tags.data ?? [])
    .filter((of) => of.parent_id === null)
    .map((group) => ({ group, kids: below(group.id) }))
    .filter(({ kids }) => kids.length > 0);

  function save(event: React.FormEvent) {
    event.preventDefault();
    const names = transfer ? [] : [payer, payee].map((each) => each.trim()).filter(Boolean);
    // The title of the transaction: what the person says it was, else who, else the way the money went.
    const memo = description.trim() || names.join(" → ") || t(`memo.${way}`);
    const counterparty = transfer ? "" : (way === "out" ? payee : payer).trim();
    record.mutate(
      {
        // The other side of the money: who was paid, or who paid.
        entry: { day, month_only: monthOnly, memo, lines, draft: false, counterparty: counterparty || null },
        category: ((!transfer && category) || null) as Parameters<typeof record.mutate>[0]["category"],
        labels: Object.entries(transfer ? {} : labels)
          .filter(([, tag_id]) => tag_id)
          .map(([group_id, tag_id]) => ({ group_id, tag_id })),
      },
      {
        onSuccess: ({ id, unsaid }) => {
          // What was not taken is said here, with the way to the record; else the record is where this leads.
          if (!unsaid) return onRecorded(id);
          setAmount("");
          setDescription("");
          setPayer("");
          setPayee("");
          setCategory("");
          setLabels({});
        },
      },
    );
  }

  const field = "flex min-w-0 flex-col gap-1 text-xs text-content-muted";
  return (
    <form onSubmit={save} aria-label={t("title")} className="card p-4 text-sm">
      {/* What is typed while a record is on its way would be cleared with it: nothing is typed then. */}
      <fieldset disabled={record.isPending} className="grid min-w-0 grid-cols-2 items-start gap-3 [&>*:not([data-pair])]:col-span-2">
        <div role="group" aria-label={t("way")} className="seg grid grid-cols-3">
          {WAYS.map((of) => (
            <button
              key={of}
              type="button"
              aria-pressed={way === of}
              onClick={() => {
                setWay(of);
                setCategory("");
              }}
            >
              {t(of)}
            </button>
          ))}
        </div>
        <div data-pair className={field}>
          <label className="flex flex-col gap-1">
            {monthOnly ? t("month") : t("date")}
            {monthOnly ? (
              <input
                type="month"
                required
                className="input py-1 text-sm"
                value={day.slice(0, 7)}
                onChange={(e) => setDay(e.target.value && `${e.target.value}-01`)}
              />
            ) : (
              <input type="date" required className="input py-1 text-sm" value={day} onChange={(e) => setDay(e.target.value)} />
            )}
          </label>
          <label className="flex items-center gap-1.5">
            <input type="checkbox" checked={monthOnly} onChange={(e) => setMonthOnly(e.target.checked)} />
            {t("monthOnly")}
          </label>
        </div>
        <label data-pair className={field}>
          {t("amount")}
          <input
            required
            inputMode="decimal"
            pattern={grouped(2)}
            placeholder="0.00"
            className="input py-1 text-right text-sm"
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
          />
        </label>
        <div>
          <Chips
            label={transfer ? t("from") : t("account")}
            options={accounts.data.map((of) => [of.id, accountLabel(of)] as const)}
            value={account}
            onChange={setAccount}
          />
        </div>
        {transfer &&
          (account && others.length === 0 ? (
            <p className="text-xs text-content-muted">{t("noOther")}</p>
          ) : (
            <div>
              <Chips label={t("to")} options={others.map((of) => [of.id, accountLabel(of)] as const)} value={other} onChange={setTo} />
            </div>
          ))}
        <label className={field}>
          {t("description")}
          <input
            maxLength={200}
            className="input py-1 text-sm"
            placeholder={t("descriptionHint")}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
          />
        </label>
        {!transfer && (
          <details>
            <summary className="flex min-h-11 cursor-pointer items-center text-sm text-accent">{t("more")}</summary>
            <div className="grid min-w-0 grid-cols-2 items-start gap-3 [&>*:not([data-pair])]:col-span-2">
          {/* The other side is who the record is about; one's own side is the account unless another name is typed. */}
          <label data-pair className={field}>
            {t("payer")}
            <input
                          maxLength={200}
              className="input py-1 text-sm"
              placeholder={way === "out" ? (accounts.data.find((of) => of.id === account)?.name ?? "") : ""}
              value={payer}
              onChange={(e) => setPayer(e.target.value)}
            />
          </label>
          <label data-pair className={field}>
            {t("payee")}
            <input
                          maxLength={200}
              className="input py-1 text-sm"
              placeholder={way === "in" ? (accounts.data.find((of) => of.id === account)?.name ?? "") : ""}
              value={payee}
              onChange={(e) => setPayee(e.target.value)}
            />
          </label>
          <div role="group" aria-label={t("category")} className="space-y-1.5">
            <p className="text-xs text-content-muted">{t("category")}</p>
            <PickTree nodes={[...branches.values()]} value={category} onPick={setCategory} />
          </div>
          {groups.map(({ group, kids }) => {
            const name = names.label(group.name);
            const picked = tags.data?.find((of) => of.id === labels[group.id]);
            return (
              <div key={group.id} role="group" aria-label={t("labelOf", { group: name })} className="space-y-1.5">
                <button
                  type="button"
                  aria-expanded={open === group.id}
                  onClick={() => setOpen(open === group.id ? "" : group.id)}
                  className="flex min-h-11 w-full items-center gap-2 text-left text-sm text-content-secondary"
                >
                  <span aria-hidden="true">{open === group.id ? "▾" : "▸"}</span>
                  {t("labelled", { group: name, name: picked ? names.label(picked.name) : t("noLabel") })}
                </button>
                {open === group.id && (
                  <PickTree nodes={kids} value={labels[group.id] ?? ""} onPick={(id) => setLabels({ ...labels, [group.id]: id })} />
                )}
              </div>
            );
          })}
            </div>
          </details>
        )}
        <div className="space-y-3">
          {tried && whole && <Preview tried={tried} />}
          {record.error && <ErrorAlert message={record.error.message} />}
          <button type="submit" disabled={record.isPending || !account || (transfer && !other)} className="btn-primary w-full py-2.5 text-sm">
            {record.isPending ? t("saving") : t("save")}
          </button>
          {record.data?.unsaid && (
            <p role="status">
              <Link href={`/transactions/${record.data.id}`} className="text-accent underline" onClick={onLeave}>
                {t("see")}
              </Link>
            </p>
          )}
          {record.data?.unsaid && <ErrorAlert message={t("savedOnly", { reason: record.data.unsaid })} />}
        </div>
      </fieldset>
    </form>
  );
}
