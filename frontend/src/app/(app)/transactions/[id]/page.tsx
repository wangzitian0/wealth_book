"use client";

// One transaction: what it was for, why the books say so, the rows that it rests on, and what a person can say of it.

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useFormatter, useTranslations } from "next-intl";
import { useState } from "react";

import {
  CashForm,
  CategoryForm,
  CorrectionForm,
  PhotoForm,
  RemarkForm,
  SplitForm,
} from "@/components/transactions/ChangeForms";
import { Labels } from "@/components/transactions/Labels";
import { MergePicker } from "@/components/transactions/MergePicker";
import { Waiting } from "@/components/transactions/Waiting";
import { ErrorAlert, Loading } from "@/components/ui";
import { Refused } from "@/lib/api/client";
import {
  type Account,
  type Category,
  type ChangeSaid,
  type Evidence,
  type Tag,
  type Transaction,
  useAccounts,
  useAddPhoto,
  useCategories,
  useSayOfTransaction,
  useTags,
  useTransaction,
  useUndoOfTransaction,
} from "@/lib/api/queries";
import { useDates } from "@/lib/dates";
import { money, signed } from "@/lib/format";
import { useMovement } from "@/lib/movement";
import { useNames } from "@/lib/names";

type Open =
  | "category"
  | "split"
  | "merge"
  | "remark"
  | "photo"
  | { correct: string }
  | { remark: string }
  | { split: string }
  | { cash: string }
  | null;

interface Sends {
  busy: boolean;
  onSay: (said: ChangeSaid) => Promise<boolean>;
}

/** The value of one change, in words. */
function useSaid(accounts: Map<string, Account>) {
  const t = useTranslations("transactions");
  const format = useFormatter();
  const dates = useDates();
  const { category } = useNames();
  return (aspect: string, value: unknown): string => {
    if (value === null) return t("detail.takenBack");
    if (aspect === "category") return category((value as { category: string }).category);
    if (aspect === "split") {
      const shares = (value as { category: string; amount: string }[]).map((of) => `${category(of.category)} ${of.amount}`);
      return format.list(shares, { type: "conjunction", style: "narrow" });
    }
    if (aspect === "amount") return String(value);
    if (aspect === "day") return dates.day(String(value));
    if (aspect === "cash") return accounts.get(String(value))?.name ?? "";
    if (aspect === "remark") {
      const { text, amount } = value as { text: string; amount: string | null };
      return amount ? `${text} ${amount}` : text;
    }
    return "";
  };
}

/** What a repayment of a card paid, or what paid for a purchase on it, each with a way to it. */
function Debts({ title, none, of }: { title: string; none: string; of: Transaction["settles"] }) {
  const dates = useDates();
  if (of.length === 0) return null;
  return (
    <section aria-label={title} className="card space-y-1 p-3 text-sm">
      <h2 className="text-content-muted">{title}</h2>
      <ul className="space-y-1">
        {of.map((each) => (
          <li key={`${each.transaction_id} ${each.currency}`} className="flex justify-between gap-3">
            {each.transaction_id ? (
              <Link href={`/transactions/${each.transaction_id}`} className="min-w-0 break-words text-accent">
                {dates.day(each.day as string)} {each.memo}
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
  splits,
  cash,
  open,
  setOpen,
  busy,
  onSay,
}: Sends & {
  of: Evidence;
  apart: boolean;
  splits: Category[] | null; // where a split says which movement: the categories to split this one over
  cash: Account[] | null; // where the money can have gone to a cash account: the accounts to choose among
  open: Open;
  setOpen: (open: Open) => void;
}) {
  const t = useTranslations("transactions");
  const dates = useDates();
  const rowId = of.row_id as string;
  const editing = typeof open === "object" && open !== null && "correct" in open && open.correct === rowId;
  const remarking = typeof open === "object" && open !== null && "remark" in open && open.remark === rowId;
  const splitting = typeof open === "object" && open !== null && "split" in open && open.split === rowId;
  const cashing = typeof open === "object" && open !== null && "cash" in open && open.cash === rowId;
  return (
    <li className="card space-y-2 p-3 text-sm">
      <div className="flex items-baseline justify-between gap-3">
        <span className="min-w-0 break-words font-medium">{of.text}</span>
        <span className="shrink-0 tabular-nums">{signed(of.money_in ? of.amount : `-${of.amount}`, of.currency)}</span>
      </div>
      <p className="flex flex-wrap items-center gap-1.5 text-xs text-content-muted">
        <span>{dates.day(of.day)}</span>
        {of.file_name && (
          <Link href={`/files/${of.file_id}`} className="break-all text-accent hover:underline">
            {of.row_number ? t("row.fileRow", { file: of.file_name, row: of.row_number }) : of.file_name}
          </Link>
        )}
        {of.struck && <span className="badge-warning">{t("common.struck")}</span>}
        {!of.struck && !of.counted && <span className="badge-muted">{t("row.duplicate")}</span>}
        {(of.read_amount || of.read_day) && (
          <span>
            {of.read_day
              ? t("row.readAmountDay", { amount: of.read_amount ?? of.amount, day: dates.day(of.read_day) })
              : t("row.readAmount", { amount: of.read_amount ?? of.amount })}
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
      ) : splitting && splits ? (
        <SplitForm
          rowId={rowId}
          categories={splits}
          moneyIn={of.money_in}
          amount={of.amount}
          busy={busy}
          onSay={onSay}
          onClose={() => setOpen(null)}
        />
      ) : cashing && cash ? (
        <CashForm
          rowId={rowId}
          currency={of.currency}
          accounts={cash}
          busy={busy}
          onSay={onSay}
          onClose={() => setOpen(null)}
        />
      ) : remarking ? (
        <RemarkForm rowId={rowId} busy={busy} onSay={onSay} onClose={() => setOpen(null)} />
      ) : of.struck ? (
        <button
          type="button"
          disabled={busy}
          className="btn-secondary py-1 text-xs"
          onClick={() => void onSay({ aspect: "void", row_id: rowId, restore: true })}
        >
          {t("row.restore")}
        </button>
      ) : (
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setOpen({ correct: rowId })}>
            {t("row.correct")}
          </button>
          <button
            type="button"
            disabled={busy}
            className="btn-secondary py-1 text-xs"
            onClick={() => void onSay({ aspect: "void", row_id: rowId, restore: false })}
          >
            {t("row.strike")}
          </button>
          {splits && (
            <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setOpen({ split: rowId })}>
              {t("detail.split")}
            </button>
          )}
          <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setOpen({ remark: rowId })}>
            {t("remark.add")}
          </button>
          {cash && !of.money_in && (
            <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setOpen({ cash: rowId })}>
              {t("cash.open")}
            </button>
          )}
          {apart && (
            <button
              type="button"
              disabled={busy}
              className="btn-secondary py-1 text-xs"
              onClick={() => void onSay({ aspect: "alone", row_id: rowId })}
            >
              {t("row.takeOut")}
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
  const t = useTranslations("transactions");
  const dates = useDates();
  const { category, how, aspect } = useNames();
  const movement = useMovement();
  const said = useSaid(accounts);
  const [open, setOpen] = useState<Open>(null);
  const say = useSayOfTransaction(of.id);
  const undo = useUndoOfTransaction(of.id);
  const picture = useAddPhoto(of.id);
  const busy = say.isPending || undo.isPending || picture.isPending;
  // An undo that would take later changes along is not a failure: the server asks, and the page asks the person.
  const asks = (error: unknown) => error instanceof Refused && error.status === 409;
  const failed = say.error ?? picture.error ?? (asks(undo.error) ? null : undo.error);
  const onSay = (change: ChangeSaid) =>
    say.mutateAsync(change).then(
      () => true,
      () => false,
    );
  const takeBack = (act: string) =>
    undo.mutate(
      { act, with_later: false },
      {
        onError: (error) => {
          if (asks(error) && window.confirm(`${t("detail.undoAnyway")}\n\n${error.message}`))
            undo.mutate({ act, with_later: true });
        },
      },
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
  // A transaction of notes alone: no row of a file says it.
  const noted = rows.length === 0 && of.how === "typed" && !of.waiting && !of.successor_id;
  const canSay = of.lines.length > 0 && (rows.length > 0 || noted);
  // A note of money between own accounts has no category to change.
  const categorised = canSay && !(noted && of.transfer);
  const amount = rows[0]?.amount ?? of.moved[0]?.amount.replace("-", "") ?? "0";
  // A withdrawal, or a payment that nobody has said: the money may still be in hand.
  const mayBeCash =
    !of.transfer && of.lines.some((line) => line.category === "CASH_WITHDRAWAL" || line.category === "TO_CONFIRM");

  return (
    <div className="space-y-4">
      <div>
        <p className="flex items-center gap-2 text-sm text-content-muted">
          {of.month_only ? t("common.monthOnly", { month: dates.month(of.day.slice(0, 7)) }) : dates.day(of.day)}
          {of.reviewed ? (
            <span className="badge-success">{t("common.reviewed")}</span>
          ) : (
            of.needs_look && <span className="badge-warning">{t("common.needsLook")}</span>
          )}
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
          {[shown.where, how(of.how)].filter(Boolean).join(" · ")}
        </p>
        {of.judged && <p className="mt-1 text-sm text-content-muted">{t("detail.judged", { why: of.judged })}</p>}
      </div>
      {failed && <ErrorAlert message={failed.message} />}
      {of.waiting && <Waiting of={of} busy={busy} onSay={onSay} />}

      <section aria-label={t("detail.category")} className="card space-y-2 p-3">
        {of.lines.length === 0 && !of.successor_id && !of.waiting && (
          <p className="text-sm text-content-muted">{t(noted ? "detail.noteStruck" : "detail.allStruck")}</p>
        )}
        {of.transfer && <p className="text-sm">{t("detail.transfer")}</p>}
        {shares.length > 0 && (
          <ul className="space-y-1">
            {shares.map((line, at) => {
              const name = line.category ? category(line.category) : (accounts.get(line.account_id)?.name ?? "");
              return (
                <li key={at} className="space-y-1 text-sm">
                  <div className="flex justify-between gap-3">
                    <span>{name}</span>
                    <span className="tabular-nums">{money(line.amount, line.currency)}</span>
                  </div>
                  {line.posting && (
                    <Labels tags={tags} filed={line.tags} busy={busy} onSay={onSay} share={{ posting: line.posting, name }} />
                  )}
                </li>
              );
            })}
          </ul>
        )}
        {categorised && open === "category" && (
          <CategoryForm
            categories={categories}
            moneyIn={moneyIn}
            payer={rows.length > 0}
            busy={busy}
            onSay={onSay}
            onClose={() => setOpen(null)}
          />
        )}
        {categorised && open === "split" && (
          <SplitForm
            categories={categories}
            moneyIn={moneyIn}
            amount={amount}
            busy={busy}
            onSay={onSay}
            onClose={() => setOpen(null)}
          />
        )}
        {categorised && open !== "category" && open !== "split" && (
          <div className="flex gap-2">
            {of.transfer && twoSides ? (
              <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void onSay({ aspect: "alone" })}>
                {t("detail.notTransfer")}
              </button>
            ) : (
              <>
                <button type="button" className="btn-secondary py-1 text-sm" onClick={() => setOpen("category")}>
                  {t("detail.changeCategory")}
                </button>
                {!of.several && (
                  <button type="button" className="btn-secondary py-1 text-sm" onClick={() => setOpen("split")}>
                    {t("detail.split")}
                  </button>
                )}
              </>
            )}
          </div>
        )}
      </section>

      {noted && of.lines.length === 0 && (
        <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void onSay({ aspect: "void", restore: true })}>
          {t("row.restore")}
        </button>
      )}

      {cash.length > 0 && (
        <section aria-label={t("detail.cashFrom")} className="card space-y-2 p-3 text-sm">
          <p className="text-content-muted">{t("detail.cashNote")}</p>
          {cash.map((each, at) => (
            <p key={at} className="break-words">
              {dates.day(each.day)} {each.text} {money(each.amount, each.currency)}
            </p>
          ))}
          <button type="button" disabled={busy} className="btn-secondary py-1" onClick={() => void onSay({ aspect: "alone" })}>
            {t("detail.notThatCash")}
          </button>
        </section>
      )}

      <Debts title={t("detail.settles")} none={t("detail.settlesUnknown")} of={of.settles} />
      <Debts title={t("detail.settledBy")} none="" of={of.settled_by} />

      {of.lines.length > 0 && <Labels tags={tags} filed={of.tags} busy={busy} onSay={onSay} />}

      {rows.length > 0 && (
        <section aria-label={t("detail.rows")} className="space-y-2">
          <h2 className="text-sm font-medium text-content-muted">{t("detail.rowsCount", { count: rows.length })}</h2>
          <ul className="space-y-2">
            {rows.map((each) => (
              <RowCard
                key={each.row_id}
                of={each}
                // Also the one line of a note can be taken off it.
                apart={rows.length > 1 || of.how === "typed"}
                splits={of.several && canSay ? categories : null}
                cash={mayBeCash ? [...accounts.values()] : null}
                open={open}
                setOpen={setOpen}
                busy={busy}
                onSay={onSay}
              />
            ))}
          </ul>
        </section>
      )}

      {(rows.length > 0 || noted) && of.lines.length > 0 && (
        <section aria-label={t("detail.actions")} className="space-y-2">
          {open === "remark" ? (
            <div className="card p-3">
              <RemarkForm busy={busy} onSay={onSay} onClose={() => setOpen(null)} />
            </div>
          ) : open === "photo" ? (
            <div className="card p-3">
              <PhotoForm
                busy={busy}
                onSend={(file, text) =>
                  picture.mutateAsync({ file, text }).then(
                    () => true,
                    () => false,
                  )
                }
                onClose={() => setOpen(null)}
              />
            </div>
          ) : (
            <div className="flex flex-wrap gap-2">
              {canSay && (
                <button type="button" className="btn-secondary py-1 text-sm" onClick={() => setOpen("merge")}>
                  {t("merge.open")}
                </button>
              )}
              <button type="button" className="btn-secondary py-1 text-sm" onClick={() => setOpen("photo")}>
                {t("photo.add")}
              </button>
              {/* A row has these on its own card. */}
              {noted && (
                <>
                  <button type="button" className="btn-secondary py-1 text-sm" onClick={() => setOpen("remark")}>
                    {t("remark.add")}
                  </button>
                  {of.several && (
                    <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void onSay({ aspect: "alone" })}>
                      {t("detail.takeApart")}
                    </button>
                  )}
                  <button type="button" disabled={busy} className="btn-secondary py-1 text-sm" onClick={() => void onSay({ aspect: "void", restore: false })}>
                    {t("row.strike")}
                  </button>
                </>
              )}
            </div>
          )}
          {open === "merge" && <MergePicker into={of} busy={busy} onSay={onSay} onClose={() => setOpen(null)} />}
        </section>
      )}

      {of.remarks.length > 0 && (
        <section aria-label={t("detail.remarks")} className="card space-y-2 p-3 text-sm">
          <h2 className="font-medium text-content-muted">{t("detail.remarks")}</h2>
          <p className="text-xs text-content-muted">{t("detail.remarksNote")}</p>
          <ul className="space-y-1">
            {of.remarks.map((each, at) => (
              <li key={at} className="flex justify-between gap-3">
                <span className="min-w-0 break-words">
                  <span className="badge-muted mr-2">{t(`remark.${each.kind as "receipt" | "remark" | "photo"}`)}</span>
                  {each.text}
                  {each.photo_id && (
                    <a
                      href={`/api/transactions/${of.id}/photos/${each.photo_id}`}
                      target="_blank"
                      rel="noreferrer"
                      className="mt-1 block"
                    >
                      {/* eslint-disable-next-line @next/next/no-img-element */}
                      <img
                        src={`/api/transactions/${of.id}/photos/${each.photo_id}`}
                        alt={each.text || t("remark.photo")}
                        className="h-24 max-w-full rounded-md border object-contain"
                      />
                    </a>
                  )}
                </span>
                {each.amount && (
                  <span className="shrink-0 tabular-nums">
                    {money(each.amount, rows.find((row) => row.row_id === each.row_id)?.currency ?? rows[0]?.currency ?? of.moved[0]?.currency)}
                  </span>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {of.changes.length > 0 && (
        <section aria-label={t("detail.changes")} className="space-y-2">
          <h2 className="text-sm font-medium text-content-muted">{t("detail.changes")}</h2>
          <ul className="card divide-y">
            {[...of.changes].reverse().map((change) => (
              <li key={change.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                <span className={`min-w-0 break-words ${change.undone ? "text-content-muted line-through" : ""}`}>
                  {aspect(change.aspect)} {said(change.aspect, change.value)}
                  <span className="ml-2 text-xs text-content-muted">{dates.moment(change.at)}</span>
                </span>
                {!change.undone && (
                  <button type="button" disabled={busy} className="btn-secondary shrink-0 py-1 text-xs" onClick={() => takeBack(change.id)}>
                    {t("detail.undo")}
                  </button>
                )}
              </li>
            ))}
          </ul>
        </section>
      )}

      {!of.reviewed && of.lines.length > 0 && (
        <button type="button" disabled={busy} className="btn-primary w-full" onClick={() => void onSay({ aspect: "reviewed" })}>
          {t("detail.looksRight")}
        </button>
      )}
    </div>
  );
}

export default function TransactionPage() {
  const t = useTranslations("transactions");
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
        {t("detail.back")}
      </button>
      {failed && <ErrorAlert message={failed.message} />}
      {transaction.data && accounts.data && categories.data && tags.data ? (
        <>
          {transaction.data.successor_id && transaction.data.lines.length === 0 && (
            <p className="alert-warning">
              {t.rich("detail.mergedInto", {
                link: (chunks) => (
                  <Link href={`/transactions/${transaction.data.successor_id}`} className="underline">
                    {chunks}
                  </Link>
                ),
              })}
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
        !failed && <Loading label={t("common.loading")} />
      )}
    </div>
  );
}
