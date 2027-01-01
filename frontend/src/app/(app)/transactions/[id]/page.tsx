"use client";

// One transaction: what it was for, why the books say so and why it wants a look, with one button for that. What it
// rests on is folded, and what else can be done with its history is in a menu.

import { DocSheet } from "@/components/files/DocSheet";
import { ChevronLeft, ChevronRight, MoreHorizontal } from "lucide-react";
import { useCalled, usePagePath } from "@/components/trail/column";
import { isStep, useTrail } from "@/lib/trail";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useFormatter, useTranslations } from "next-intl";
import { useContext, useState } from "react";

import { Sheet } from "@/components/Sheet";
import {
  CashForm,
  CategoryForm,
  CategorySelect,
  CorrectionForm,
  offered,
  PhotoForm,
  RemarkForm,
  SplitForm,
} from "@/components/transactions/ChangeForms";
import { choiceOf, choiceValue } from "@/components/books/NodeOptions";
import { Chosen } from "@/components/transactions/chosen";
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
import { add, isNegative, isZero, negate } from "@/lib/decimal";
import { money, signed } from "@/lib/format";
import { useMovement } from "@/lib/movement";
import { useNames } from "@/lib/names";
import { useReads, useMemoWords } from "@/lib/server-words";

type Open =
  | "category"
  | "split"
  | "merge"
  | "remark"
  | "photo"
  | "correct" // a note that no line stands for
  | { share: number } // one part of a split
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
    if (aspect === "account") return accounts.get((value as { to: string }).to)?.name ?? "";
    if (aspect === "remark") {
      const { text, amount } = value as { text: string; amount: string | null };
      return amount ? `${text} ${amount}` : text;
    }
    return "";
  };
}

/** How the money of a transaction was settled, with the sum that holds it together: what a repayment paid, what paid
 * for a purchase on a card and what is still owed of it, or that a bank account paid on the spot. */
function Settlement({ of, accounts }: { of: Transaction; accounts: Map<string, Account> }) {
  const t = useTranslations("transactions.detail");
  const dates = useDates();
  const lines = of.lines.map((line) => ({ ...line, account: accounts.get(line.account_id) }));
  const card = lines.filter((line) => line.account?.nature === "card");
  const bank = lines.filter((line) => line.account?.nature === "bank");
  const sum = (rows: { amount: string }[]) => add("0", ...rows.map((each) => each.amount));

  const row = (key: string, says: React.ReactNode, amount?: string, href?: string) => (
    <li key={key} className="flex items-baseline justify-between gap-3 px-3 py-2.5">
      {href ? (
        <Link href={href} className="min-w-0 break-words text-accent">
          {says}
        </Link>
      ) : (
        <span className="min-w-0 break-words">{says}</span>
      )}
      {amount && <span className="shrink-0 tabular-nums">{amount}</span>}
    </li>
  );
  const block = (label: string, heading: string, rows: React.ReactNode, tie?: string) => (
    <section aria-label={label} className="space-y-1.5">
      <h2 className="text-sm font-medium text-content-muted">{heading}</h2>
      <ul className="card divide-y overflow-hidden text-sm">{rows}</ul>
      {tie && <p className="px-1 text-xs text-status-success">✓ {tie}</p>}
    </section>
  );

  if (of.settles.length > 0) {
    const currency = of.settles[0].currency;
    const parts = of.settles.filter((each) => each.currency === currency);
    const paid = sum(parts);
    const known = sum(parts.filter((each) => each.transaction_id));
    const count = parts.filter((each) => each.transaction_id).length;
    return block(
      t("settles"),
      t("repaid", { amount: money(paid, currency), count }),
      <>
        {of.settles.map((each) =>
          row(
            `${each.transaction_id} ${each.currency}`,
            each.transaction_id ? `${dates.day(each.day as string)} ${each.memo}` : t("settlesUnknown"),
            money(each.amount, each.currency),
            each.transaction_id ? `/transactions/${each.transaction_id}` : undefined,
          ),
        )}
        {bank[0] && row("from", t("paidFrom", { day: dates.day(of.day), account: bank[0].account!.name }))}
      </>,
      isZero(add(paid, negate(known)))
        ? t("tieRepaid", { amount: money(paid, currency) })
        : t("tieRepaidPart", {
            amount: money(paid, currency),
            known: money(known, currency),
            rest: money(add(paid, negate(known)), currency),
          }),
    );
  }

  const charged = card.filter((line) => line.direction === "credit");
  if (charged.length > 0) {
    const currency = charged[0].currency;
    const whole = sum(charged.filter((each) => each.currency === currency));
    const paid = sum(of.settled_by.filter((each) => each.currency === currency));
    const left = add(whole, negate(paid));
    const rest = isNegative(left) ? "0" : left;
    return block(
      t("settledBy"),
      t("settlement"),
      <>
        {of.settled_by.map((each) =>
          row(
            `${each.transaction_id} ${each.currency}`,
            `${dates.day(each.day as string)} ${each.memo}`,
            money(each.amount, each.currency),
            `/transactions/${each.transaction_id}`,
          ),
        )}
        {!isZero(rest) && row("owed", t("owed"), money(rest, currency))}
      </>,
      t("tieCard", {
        amount: money(whole, currency),
        paid: money(paid, currency),
        rest: money(rest, currency),
      }),
    );
  }

  return block(
    t("settlement"),
    t("settlement"),
    bank[0]
      ? row("now", t("paidNow", { day: dates.day(of.day), account: bank[0].account!.name }))
      : row("none", t("noCash")),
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
  const [showing, setShowing] = useState(false);
  return (
    <li className="card space-y-2 p-3 text-sm">
      <div className="flex items-baseline justify-between gap-3">
        <span className="min-w-0 break-words font-medium">{of.text}</span>
        <span className="shrink-0 tabular-nums">{signed(of.money_in ? of.amount : `-${of.amount}`, of.currency)}</span>
      </div>
      <p className="flex flex-wrap items-center gap-1.5 text-xs text-content-muted">
        <span>{dates.day(of.day)}</span>
        {of.file_name && (
          // The statement over the page, with this line marked; the file's own page is where a new tab leads.
          <Link
            href={`/files/${of.file_id}`}
            className="break-all text-accent hover:underline"
            onClick={(event) => {
              if (event.ctrlKey || event.metaKey || event.shiftKey) return;
              event.preventDefault();
              setShowing(true);
            }}
          >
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
        <RemarkForm rowId={rowId} hint={t("remark.ofLine")} busy={busy} onSay={onSay} onClose={() => setOpen(null)} />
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
            className="btn-danger py-1 text-xs"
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
      {showing && <DocSheet fileId={of.file_id} row={rowId} onClose={() => setShowing(false)} />}
    </li>
  );
}

interface Books {
  accounts: Map<string, Account>;
  categories: Category[];
  tags: Tag[];
}

/** The one button that deals with what stands open: it does something, or leads to where it is done. */
type Main =
  | { label: string; run: () => unknown; looksRight?: boolean }
  | { label: string; href: string; looksRight?: false };

function One({ of, accounts, categories, tags, heading: Heading }: { of: Transaction; heading: "h1" | "h2" } & Books) {
  const t = useTranslations("transactions");
  const dates = useDates();
  const { category, how, aspect } = useNames();
  const movement = useMovement();
  const reads = useReads();
  const words = useMemoWords();
  const said = useSaid(accounts);
  const [open, setOpen] = useState<Open>(null);
  const [menu, setMenu] = useState(false);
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
  // The last thing said of what the money was for, which is taken back where it was said.
  const lastSaid = of.changes
    .filter((each) => !each.undone && (each.aspect === "category" || each.aspect === "split"))
    .at(-1);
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
  const pending = of.lines.some((line) => line.category === "TO_CONFIRM");
  const struck = of.lines.length === 0 && !of.successor_id && !of.waiting && (rows.length > 0 || noted);
  const oneWay = categorised && !(of.transfer && twoSides); // else a category is not what is said of it
  // Parts of one amount over several categories: each can be changed by itself, the others staying as they are.
  const split =
    categorised && !of.transfer && !of.several && shares.length > 1 &&
    shares.every((line) => line.category && line.currency === shares[0].currency && line.direction === shares[0].direction);
  const partOf = (line: Transaction["lines"][number]) => {
    const name = accounts.get(line.account_id)?.name;
    const named = categories.find((each) => each.code === line.category)?.accounts.includes(name ?? "");
    return { choice: choiceValue(line.category!, named ? name : null), amount: line.amount };
  };
  // What is left over is to confirm without being said, so it is left out of what is said.
  const parts = split ? shares.filter((line) => line.category !== "TO_CONFIRM").map(partOf) : [];
  const changePart = async (at: number, choice: string) => {
    const said = shares
      .map((line, index) => ({ ...partOf(line), ...(index === at ? { choice } : {}) }))
      .filter((part) => part.choice !== "TO_CONFIRM")
      .map((part) => ({ ...choiceOf(part.choice), amount: part.amount }));
    if (await onSay({ aspect: "split", shares: said })) setOpen(null);
  };

  // Why it wants a look, where the card does not say it already.
  const why =
    of.waiting || struck
      ? null
      : of.how === "balance"
        ? "balance"
        : pending
          ? "pending"
          : of.needs_look
            ? of.how === "model"
              ? "model"
              : of.judged
                ? "judged"
                : "moved"
            : of.listed_twice && !of.reviewed
              ? "twice"
              : null;

  function mainButton(): Main | null {
    if (of.waiting) return null; // its answers are with the question
    if (struck) return { label: t("row.restore"), run: () => onSay({ aspect: "void", restore: true }) };
    if (of.how === "balance" && of.evidence.length > 0)
      return { label: t("detail.openStatement"), href: `/files/${of.evidence[0].file_id}` };
    if (pending && oneWay)
      return shares.length > 1 && !of.several
        ? { label: t("detail.changeSplit"), run: () => setOpen("split") }
        : { label: t("detail.chooseCategory"), run: () => setOpen("category") };
    if (of.reviewed || of.lines.length === 0) return null;
    return { label: t("detail.looksRight"), run: () => onSay({ aspect: "reviewed" }), looksRight: true };
  }
  const main = mainButton();

  // What else can be done, under the menu.
  const more: [string, () => unknown][] = [];
  if (oneWay && !of.several) more.push([t(split ? "detail.splitMore" : "detail.split"), () => setOpen("split")]);
  if (split) more.push([t("detail.unsplit"), () => setOpen("category")]);
  if ((rows.length > 0 || noted) && of.lines.length > 0) {
    if (canSay) more.push([t("merge.open"), () => setOpen("merge")]);
    more.push([t("photo.add"), () => setOpen("photo")]);
    // A row has these on its own card.
    if (noted) {
      if (!of.several) more.push([t("waiting.correct"), () => setOpen("correct")]);
      more.push([t("remark.add"), () => setOpen("remark")]);
      if (of.several) more.push([t("detail.takeApart"), () => onSay({ aspect: "alone" })]);
      more.push([t("row.strike"), () => onSay({ aspect: "void", restore: false })]);
    }
  }
  if (!of.reviewed && of.lines.length > 0 && !main?.looksRight)
    more.push([t("detail.leave"), () => onSay({ aspect: "reviewed" })]);

  // What is booked of the movement that something was added to: a receipt can say another amount.
  const rowOf = (rowId: string | null) => rows.find((row) => row.row_id === rowId) ?? rows[0];
  const bookedOf = (rowId: string | null) => rowOf(rowId)?.amount ?? amount;
  const currencyOf = (rowId: string | null) => rowOf(rowId)?.currency ?? of.moved[0]?.currency;

  // One share of one category, which the person can change: the row itself is the way to it.
  const only = categorised && !split && !of.transfer && shares.length === 1 ? shares[0] : undefined;
  const single = only && !only.posting && {
    name: only.category ? category(only.category) : (accounts.get(only.account_id)?.name ?? ""),
    amount: money(only.amount, only.currency),
  };

  const folded = rows.length + cash.length + of.remarks.length;
  const settled = of.lines.length > 0;

  return (
    <div className="space-y-3">
      <div className="card p-3.5">
        <div className="flex items-start justify-between gap-3">
          <p className="flex items-center gap-2 text-sm text-content-muted">
            {of.month_only ? t("common.monthOnly", { month: dates.month(of.day.slice(0, 7)) }) : dates.day(of.day)}
            {of.waiting ? (
              <span className="badge-warning">{t("waiting.badge")}</span>
            ) : of.reviewed ? (
              <span className="badge-success">{t("common.reviewed")}</span>
            ) : (
              of.needs_look && <span className="badge-warning">{t("common.needsLook")}</span>
            )}
          </p>
          {(more.length > 0 || of.changes.length > 0) && (
            <button
              type="button"
              aria-label={t("detail.actions")}
              className="btn-secondary px-2 py-1"
              onClick={() => setMenu(true)}
            >
              <MoreHorizontal className="h-4 w-4" />
            </button>
          )}
        </div>
        <Heading className="mt-1 break-words text-xl font-semibold">{words(of.memo)}</Heading>
        <p className="mt-1 text-[30px] font-bold leading-tight tabular-nums">
          {of.moved.map(({ currency, amount }) => (
            <span key={currency} className={`mr-3 ${!of.transfer && Number(amount) > 0 ? "text-status-success" : ""}`}>
              {of.transfer ? money(amount, currency) : signed(amount, currency)}
            </span>
          ))}
        </p>
        {/* Why it is booked so: how it was decided, and what was said for it. */}
        <div className="mt-2 space-y-1 border-l-[3px] border-accent pl-2.5 text-[13px] text-content-muted">
          <p className="break-words">
            {how(of.how) && <span className="badge-warning mr-1.5">{how(of.how)}</span>}
            {shown.where}
          </p>
          {of.judged && reads(of.judged) && <p>{t("detail.judged", { why: of.judged })}</p>}
          {of.model_reason && reads(of.model_reason) && <p className="break-words">{t("detail.modelSays", { reason: of.model_reason })}</p>}
        </div>
      </div>
      {failed && <ErrorAlert message={failed.message} />}
      {of.waiting && <Waiting of={of} busy={busy} onSay={onSay} />}
      {why && (
        <p role="note" className="alert-warning">
          {t(`detail.why.${why}`)}
        </p>
      )}

      {/* A note that waits has no line: its question above is all there is to say of what it was. */}
      <div className="card divide-y overflow-hidden empty:hidden">
      {(of.lines.length > 0 || !of.waiting) && (
        <section aria-label={t("detail.category")} className="space-y-2 px-3.5 py-2">
          {of.lines.length === 0 && !of.successor_id && !of.waiting && (
            <p className="text-sm text-content-muted">{t(noted ? "detail.noteStruck" : "detail.allStruck")}</p>
          )}
          {of.transfer && <p className="text-sm">{t("detail.transfer")}</p>}
          {single && open === null && (
            <button
              type="button"
              aria-label={t("detail.changeCategory")}
              className="flex min-h-11 w-full items-center gap-3 text-left text-sm"
              onClick={() => setOpen("category")}
            >
              <span className="min-w-10 shrink-0 text-content-muted">{t("detail.category")}</span>
              <span className="min-w-0 grow break-words font-semibold">{single.name}</span>
              <span className="sr-only">{single.amount}</span>
              <ChevronRight aria-hidden="true" className="h-4 w-4 shrink-0 text-content-faint" />
            </button>
          )}
          {shares.length > 0 && !(single && open === null) && (
            <ul className="space-y-1">
              {shares.map((line, at) => {
                const name = line.category ? category(line.category) : (accounts.get(line.account_id)?.name ?? "");
                return (
                  <li key={at} className="space-y-1 text-sm">
                    <div className="flex justify-between gap-3">
                      <span>{name}</span>
                      <span className="tabular-nums">{money(line.amount, line.currency)}</span>
                    </div>
                    {split &&
                      (typeof open === "object" && open !== null && "share" in open && open.share === at ? (
                        <div className="flex gap-2">
                          <CategorySelect
                            label={t("forms.categoryOfPart", { name })}
                            categories={offered(categories, moneyIn)}
                            value=""
                            onChange={(choice) => void changePart(at, choice)}
                          />
                          <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setOpen(null)}>
                            {t("common.cancel")}
                          </button>
                        </div>
                      ) : (
                        <button
                          type="button"
                          className="text-xs text-accent"
                          aria-label={t("forms.changePartOf", { name, amount: money(line.amount, line.currency) })}
                          onClick={() => setOpen({ share: at })}
                        >
                          {t("forms.changePart")}
                        </button>
                      ))}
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
              split={split}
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
              now={parts}
              busy={busy}
              onSay={onSay}
              onClose={() => setOpen(null)}
            />
          )}
          {categorised && !single && open !== "category" && open !== "split" && !split && (
            <div className="flex gap-2">
              {of.transfer && twoSides ? (
                <button
                  type="button"
                  disabled={busy}
                  className="btn-secondary py-1 text-sm"
                  onClick={() => void onSay({ aspect: "alone" })}
                >
                  {t("detail.notTransfer")}
                </button>
              ) : (
                <button type="button" className="btn-secondary py-1 text-sm" onClick={() => setOpen("category")}>
                  {t("detail.changeCategory")}
                </button>
              )}
            </div>
          )}
          {lastSaid && open === null && (
            <p className="flex items-center justify-between gap-3 border-t pt-2 text-sm text-content-muted">
              <span className="min-w-0 break-words">
                {aspect(lastSaid.aspect)} {said(lastSaid.aspect, lastSaid.value)}
              </span>
              <button
                type="button"
                disabled={busy}
                className="btn-secondary shrink-0 py-1 text-xs"
                onClick={() => takeBack(lastSaid.id)}
              >
                {t("detail.undo")}
              </button>
            </p>
          )}
        </section>
      )}

      {of.lines.length > 0 && <Labels tags={tags} filed={of.tags} busy={busy} onSay={onSay} />}
      </div>

      {open === "correct" && (
        <div className="card p-3">
          <CorrectionForm amount={amount} day={of.day} busy={busy} onSay={onSay} onClose={() => setOpen(null)} />
        </div>
      )}
      {open === "remark" && (
        <div className="card p-3">
          <RemarkForm hint={t(rows.length ? "remark.ofLine" : "remark.ofNote")} busy={busy} onSay={onSay} onClose={() => setOpen(null)} />
        </div>
      )}
      {open === "photo" && (
        <div className="card p-3">
          <PhotoForm
            hint={t(rows.length ? "remark.ofLine" : "remark.ofNote")}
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
      )}
      {open === "merge" && <MergePicker into={of} busy={busy} onSay={onSay} onClose={() => setOpen(null)} />}

      {(folded > 0 || settled) && (
        <details>
          <summary className="card cursor-pointer p-3 text-sm font-medium">
            {t(settled ? "detail.evidenceSettled" : "detail.evidence", { count: folded })}
          </summary>
          <div className="mt-3 space-y-4">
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

            {of.lines.length > 0 && <Settlement of={of} accounts={accounts} />}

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
                        <span className="shrink-0 text-right tabular-nums">
                          {money(each.amount, currencyOf(each.row_id))}
                          {Number(each.amount) !== Number(bookedOf(each.row_id)) && (
                            <span className="block text-xs text-status-warning">
                              {t("remark.booked", { amount: money(bookedOf(each.row_id), currencyOf(each.row_id)) })}
                            </span>
                          )}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        </details>
      )}

      {main && open === null &&
        ("href" in main ? (
          <Link href={main.href} className="btn-primary block w-full text-center">
            {main.label}
          </Link>
        ) : (
          <button type="button" disabled={busy} className="btn-primary w-full" onClick={() => void main.run()}>
            {main.label}
          </button>
        ))}

      {menu && (
        <Sheet title={t("detail.actions")} onClose={() => setMenu(false)}>
          <div className="space-y-4">
            {more.length > 0 && (
              <ul className="card divide-y">
                {more.map(([label, run]) => (
                  <li key={label}>
                    <button
                      type="button"
                      disabled={busy}
                      className="w-full px-3 py-3 text-left text-sm hover:bg-surface-muted"
                      onClick={() => {
                        setMenu(false);
                        void run();
                      }}
                    >
                      {label}
                    </button>
                  </li>
                ))}
              </ul>
            )}
            {of.changes.length > 0 && (
              <section aria-label={t("detail.changes")} className="space-y-2">
                <h3 className="text-sm font-medium text-content-muted">{t("detail.changes")}</h3>
                <ul className="card divide-y">
                  {[...of.changes].reverse().map((change) => (
                    <li key={change.id} className="flex items-center justify-between gap-3 px-3 py-2 text-sm">
                      <span className={`min-w-0 break-words ${change.undone ? "text-content-muted line-through" : ""}`}>
                        {aspect(change.aspect)} {said(change.aspect, change.value)}
                        <span className="ml-2 text-xs text-content-muted">{dates.moment(change.at)}</span>
                      </span>
                      {!change.undone && (
                        <button
                          type="button"
                          disabled={busy}
                          className="btn-secondary shrink-0 py-1 text-xs"
                          onClick={() => {
                            setMenu(false);
                            takeBack(change.id);
                          }}
                        >
                          {t("detail.undo")}
                        </button>
                      )}
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        </Sheet>
      )}
    </div>
  );
}

export default function TransactionPage() {
  const t = useTranslations("transactions");
  const chosen = useContext(Chosen); // the first of the list on a wide screen: it has no address of its own
  const params = useParams<{ id: string }>();
  const id = chosen ?? params.id;
  const router = useRouter();
  const path = usePagePath();
  const stepped = isStep(path, useTrail().paths); // the bar of the way down is its bar
  const transaction = useTransaction(id);
  useCalled(transaction.data?.memo);
  const accounts = useAccounts();
  const categories = useCategories();
  const tags = useTags();
  const failed = transaction.error ?? accounts.error ?? categories.error ?? tags.error;

  return (
    <div className="space-y-4">
      {!chosen && !stepped && (
        // On a phone it is the bar of the page, with the bell at its end; its words are the way back.
        <div className="flex min-h-11 items-center gap-1 text-sm max-md:-mx-3.5 max-md:-mt-4 max-md:min-h-[58px] max-md:border-b max-md:px-2 max-md:pr-14">
          <button type="button" aria-label={t("detail.back")} className="back shrink-0 gap-0.5 !no-underline" onClick={() => router.back()}>
            <ChevronLeft aria-hidden="true" className="h-[22px] w-[22px]" />
            {t("audit.title")}
          </button>
          {/* The name of the transaction, drawn and not written: the heading below says it. */}
          <span
            aria-hidden="true"
            data-memo={transaction.data?.memo ?? ""}
            className="min-w-0 truncate font-bold before:mr-1 before:font-normal before:text-content-faint before:content-['›'] after:content-[attr(data-memo)]"
          />
        </div>
      )}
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
            key={transaction.data.id}
            heading={chosen ? "h2" : "h1"}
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
