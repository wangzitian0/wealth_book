"use client";

// One transaction: what it was for, why the books say so, the rows that it rests on, and what a person can say of it.

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useState } from "react";

import { CategoryForm, CorrectionForm, SplitForm } from "@/components/transactions/ChangeForms";
import { Labels } from "@/components/transactions/Labels";
import { Waiting } from "@/components/transactions/Waiting";
import { ErrorAlert, Loading } from "@/components/ui";
import {
  type Account,
  type Category,
  type ChangeSaid,
  type Evidence,
  type Tag,
  type Transaction,
  useAccounts,
  useCategories,
  useSayOfTransaction,
  useTags,
  useTransaction,
  useUndoOfTransaction,
} from "@/lib/api/queries";
import { money, moment, signed } from "@/lib/format";
import { movement } from "@/lib/movement";
import { ASPECT_NAMES, categoryName, chineseDay, chineseMonth, HOW_NAMES } from "@/lib/words";

type Open = "category" | "split" | { correct: string } | null;

interface Sends {
  busy: boolean;
  onSay: (said: ChangeSaid) => Promise<boolean>;
}

/** The value of one change, in words. */
function said(aspect: string, value: unknown): string {
  if (value === null) return "收回";
  if (aspect === "category") return categoryName((value as { category: string }).category);
  if (aspect === "split") {
    return (value as { category: string; amount: string }[])
      .map((of) => `${categoryName(of.category)} ${of.amount}`)
      .join("、");
  }
  if (aspect === "amount") return String(value);
  if (aspect === "day") return chineseDay(String(value));
  return "";
}

/** What a repayment of a card paid, or what paid for a purchase on it, each with a way to it. */
function Debts({ title, none, of }: { title: string; none: string; of: Transaction["settles"] }) {
  if (of.length === 0) return null;
  return (
    <section aria-label={title} className="card space-y-1 p-3 text-sm">
      <h2 className="text-content-muted">{title}</h2>
      <ul className="space-y-1">
        {of.map((each) => (
          <li key={`${each.transaction_id} ${each.currency}`} className="flex justify-between gap-3">
            {each.transaction_id ? (
              <Link href={`/transactions/${each.transaction_id}`} className="min-w-0 break-words text-accent">
                {chineseDay(each.day as string)} {each.memo}
              </Link>
            ) : (
              <span className="min-w-0 break-words">{none}</span>
            )}
            <span className="shrink-0 tabular-nums">{money(each.amount, each.currency)}</span>
          </li>
        ))}
      </ul>
    </section>
  );
}

function RowCard({
  of,
  apart,
  open,
  setOpen,
  busy,
  onSay,
}: Sends & { of: Evidence; apart: boolean; open: Open; setOpen: (open: Open) => void }) {
  const rowId = of.row_id as string;
  const editing = typeof open === "object" && open?.correct === rowId;
  return (
    <li className="card space-y-2 p-3 text-sm">
      <div className="flex items-baseline justify-between gap-3">
        <span className="min-w-0 break-words font-medium">{of.text}</span>
        <span className="shrink-0 tabular-nums">{signed(of.money_in ? of.amount : `-${of.amount}`, of.currency)}</span>
      </div>
      <p className="flex flex-wrap items-center gap-1.5 text-xs text-content-muted">
        <span>{chineseDay(of.day)}</span>
        {of.file_name && (
          <Link href={`/files/${of.file_id}`} className="break-all text-accent hover:underline">
            {of.file_name}
            {of.row_number ? ` 第 ${of.row_number} 行` : ""}
          </Link>
        )}
        {of.struck && <span className="badge-warning">已废弃</span>}
        {!of.struck && !of.counted && <span className="badge-muted">重复</span>}
        {(of.read_amount || of.read_day) && (
          <span>
            文件上写的是 {of.read_amount ?? of.amount}
            {of.read_day ? `，${chineseDay(of.read_day)}` : ""}
          </span>
        )}
      </p>
      {editing ? (
        <CorrectionForm
          rowId={rowId}
          amount={of.amount}
          day={of.day}
          busy={busy}
          onSay={onSay}
          onClose={() => setOpen(null)}
        />
      ) : of.struck ? (
        <button
          type="button"
          disabled={busy}
          className="btn-secondary py-1 text-xs"
          onClick={() => void onSay({ aspect: "void", row_id: rowId, restore: true })}
        >
          恢复
        </button>
      ) : (
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setOpen({ correct: rowId })}>
            改金额/日期
          </button>
          <button
            type="button"
            disabled={busy}
            className="btn-secondary py-1 text-xs"
            onClick={() => void onSay({ aspect: "void", row_id: rowId, restore: false })}
          >
            废弃
          </button>
          {apart && (
            <button
              type="button"
              disabled={busy}
              className="btn-secondary py-1 text-xs"
              onClick={() => void onSay({ aspect: "alone", row_id: rowId })}
            >
              移出这笔
            </button>
          )}
        </div>
      )}
    </li>
  );
}

interface Books {
  accounts: Map<string, Account>;
  categories: Category[];
  tags: Tag[];
}

function One({ of, accounts, categories, tags }: { of: Transaction } & Books) {
  const [open, setOpen] = useState<Open>(null);
  const say = useSayOfTransaction(of.id);
  const undo = useUndoOfTransaction(of.id);
  const busy = say.isPending || undo.isPending;
  const failed = say.error ?? undo.error;
  const onSay = (change: ChangeSaid) =>
    say.mutateAsync(change).then(
      () => true,
      () => false,
    );

  const shown = movement(of, accounts);
  const rows = of.evidence.filter((each) => each.row_id);
  const cash = of.evidence.filter((each) => each.kind === "cash");
  const own = new Set([...of.paid_from, ...of.paid_to]);
  // What the money was for: the lines that have a category, and of no transfer also those on no own account.
  const shares = of.lines.filter((line) => line.category || (!of.transfer && !own.has(line.account_id)));
  // Rows on both sides: two files list it, one the money that left and one the money that arrived.
  const twoSides = new Set(rows.map((each) => each.money_in)).size === 2;
  const moneyIn = rows.length ? rows[0].money_in : of.moved.some((each) => !each.amount.startsWith("-"));
  const canSay = rows.length > 0 && of.lines.length > 0;

  return (
    <div className="space-y-4">
      <div>
        <p className="flex items-center gap-2 text-sm text-content-muted">
          {of.month_only ? `${chineseMonth(of.day.slice(0, 7))}（哪天不知道）` : chineseDay(of.day)}
          {of.reviewed ? <span className="badge-success">✓ 已看</span> : of.needs_look && <span className="badge-warning">要看</span>}
        </p>
        <h1 className="mt-1 break-words text-xl font-semibold">{of.memo}</h1>
        <p className="mt-1 text-2xl tabular-nums">
          {of.moved.map(({ currency, amount }) => (
            <span key={currency} className="mr-3">
              {of.transfer ? money(amount, currency) : signed(amount, currency)}
            </span>
          ))}
        </p>
        <p className="mt-1 text-sm text-content-muted">
          {[shown.where, HOW_NAMES[of.how]].filter(Boolean).join(" · ")}
        </p>
      </div>
      {failed && <ErrorAlert message={failed.message} />}
      {of.waiting && <Waiting of={of} busy={busy} onSay={onSay} />}

      <section aria-label="科目" className="card space-y-2 p-3">
        {of.lines.length === 0 && !of.successor_id && !of.waiting && (
          <p className="text-sm text-content-muted">这笔的明细都废弃了，不计入任何报表。</p>
        )}
        {of.transfer && <p className="text-sm">账户间转账，不算收入也不算支出。</p>}
        {shares.length > 0 && (
          <ul className="space-y-1">
            {shares.map((line, at) => (
              <li key={at} className="flex justify-between gap-3 text-sm">
                <span>{line.category ? categoryName(line.category) : accounts.get(line.account_id)?.name}</span>
                <span className="tabular-nums">{money(line.amount, line.currency)}</span>
              </li>
            ))}
          </ul>
        )}
        {canSay && open === "category" && (
          <CategoryForm categories={categories} moneyIn={moneyIn} busy={busy} onSay={onSay} onClose={() => setOpen(null)} />
        )}
        {canSay && open === "split" && (
          <SplitForm
            categories={categories}
            moneyIn={moneyIn}
            amount={rows[0].amount}
            busy={busy}
            onSay={onSay}
            onClose={() => setOpen(null)}
          />
        )}
        {canSay && open !== "category" && open !== "split" && (
          <div className="flex gap-2">
            {of.transfer && twoSides ? (
              <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void onSay({ aspect: "alone" })}>
                不是互转
              </button>
            ) : (
              <>
                <button type="button" className="btn-secondary py-1 text-sm" onClick={() => setOpen("category")}>
                  改科目
                </button>
                <button type="button" className="btn-secondary py-1 text-sm" onClick={() => setOpen("split")}>
                  拆分
                </button>
              </>
            )}
          </div>
        )}
      </section>

      {cash.length > 0 && (
        <section aria-label="现金来自" className="card space-y-2 p-3 text-sm">
          <p className="text-content-muted">这笔现金来自取现，不另算一笔支出。</p>
          {cash.map((each, at) => (
            <p key={at} className="break-words">
              {chineseDay(each.day)} {each.text} {money(each.amount, each.currency)}
            </p>
          ))}
          <button type="button" disabled={busy} className="btn-secondary py-1" onClick={() => void onSay({ aspect: "alone" })}>
            不是取的这笔钱
          </button>
        </section>
      )}

      <Debts title="还清了这些消费" none="之前欠下的，不知道是哪几笔" of={of.settles} />
      <Debts title="这笔是什么时候还的" none="" of={of.settled_by} />

      {of.lines.length > 0 && <Labels tags={tags} filed={of.tags} busy={busy} onSay={onSay} />}

      {rows.length > 0 && (
        <section aria-label="明细" className="space-y-2">
          <h2 className="text-sm font-medium text-content-muted">明细 {rows.length}</h2>
          <ul className="space-y-2">
            {rows.map((each) => (
              <RowCard
                key={each.row_id}
                of={each}
                // Also the one line of a note can be taken off it.
                apart={rows.length > 1 || of.how === "typed"}
                open={open}
                setOpen={setOpen}
                busy={busy}
                onSay={onSay}
              />
            ))}
          </ul>
        </section>
      )}

      {of.changes.length > 0 && (
        <section aria-label="改动记录" className="space-y-2">
          <h2 className="text-sm font-medium text-content-muted">改动记录</h2>
          <ul className="card divide-y">
            {[...of.changes].reverse().map((change) => (
              <li key={change.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                <span className={`min-w-0 break-words ${change.undone ? "text-content-muted line-through" : ""}`}>
                  {ASPECT_NAMES[change.aspect]} {said(change.aspect, change.value)}
                  <span className="ml-2 text-xs text-content-muted">{moment(change.at)}</span>
                </span>
                {!change.undone && (
                  <button type="button" disabled={busy} className="btn-secondary shrink-0 py-1 text-xs" onClick={() => undo.mutate(change.id)}>
                    撤销
                  </button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {!of.reviewed && of.lines.length > 0 && (
        <button type="button" disabled={busy} className="btn-primary w-full" onClick={() => void onSay({ aspect: "reviewed" })}>
          没问题
        </button>
      )}
    </div>
  );
}

export default function TransactionPage() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const transaction = useTransaction(id);
  const accounts = useAccounts();
  const categories = useCategories();
  const tags = useTags();
  const failed = transaction.error ?? accounts.error ?? categories.error ?? tags.error;

  return (
    <div className="space-y-4">
      <button type="button" className="btn-secondary py-1 text-sm" onClick={() => router.back()}>
        ‹ 返回
      </button>
      {failed && <ErrorAlert message={failed.message} />}
      {transaction.data && accounts.data && categories.data && tags.data ? (
        <>
          {transaction.data.successor_id && transaction.data.lines.length === 0 && (
            <p className="alert-warning">
              这笔已经并进另一笔。
              <Link href={`/transactions/${transaction.data.successor_id}`} className="underline">
                去看那一笔
              </Link>
            </p>
          )}
          <One
            of={transaction.data}
            accounts={new Map(accounts.data.map((account) => [account.id, account]))}
            categories={categories.data}
            tags={tags.data}
          />
        </>
      ) : (
        !failed && <Loading label="正在读取" />
      )}
    </div>
  );
}
