import Link from "next/link";
import { useTranslations } from "next-intl";
import { useEffect, useId, useState } from "react";

import { useSaid } from "@/lib/said";
import { CategoryPicker } from "@/components/books/CategoryPicker";
import { choiceOf, choiceValue } from "@/components/books/NodeOptions";
import { FilingAnswer, OmittedAnswer } from "@/components/accounts/BalanceAnswers";
import { NoteLines } from "@/components/books/NoteLines";
import { FileQuestions } from "@/components/files/FileQuestions";
import { NEW_ACCOUNT, newAccountIn, NewAccountFields } from "@/components/files/NewAccount";
import { CorrectionForm } from "@/components/transactions/ChangeForms";
import {
  type Account,
  type Category,
  type NewAccount,
  type Point,
  useCreateAccount,
  useSayOfTransaction,
  type Word,
} from "@/lib/api/queries";
import { monthsBetween, useCoverageText } from "@/lib/coverage";
import { useDates } from "@/lib/dates";
import { money } from "@/lib/format";
import { useNames } from "@/lib/names";

const TAKE_BACK = "take back";
/** The choice that says cash paid: the account of that name is made first. */
const CASH = "cash";

/** What is said about one thing, in words. */
export function useSays() {
  const t = useTranslations("home.point");
  const { day } = useDates();
  const said = useSaid();
  const covered = useCoverageText();
  return (point: Point) => {
    const dated = point.day ? "yes" : "no";
    const on = point.day ? day(point.day) : "";
    if (point.kind === "note") {
      const kind = point.receipt ? "receipt" : "record";
      return t("note", { kind, dated, day: on, reason: point.reason ?? "alike" });
    }
    if (point.kind === "same") return t("same", { day: on, text: point.name });
    if (point.kind === "omitted") return t("omitted", { day: on });
    if (point.kind === "filing") return t("filing", { how: point.reason!, name: point.balance_name! });
    // A file that could not be read, or a list of holdings that does not add up, says why itself.
    if (point.reason) return said(point.reason);
    if (point.kind === "account") return t("account");
    if (point.kind === "holding") return t("holding");
    if (point.kind === "currency") return t("currency", { currency: point.currency! });
    if (point.kind === "which_account") return t("whichAccount");
    if (point.kind === "receipt") return t("receipt", { dated, day: on });
    if (point.kind === "difference") {
      if (point.gap_from && point.gap_to) {
        // The two days are held by a file, and so are their months: the missing ones are those between, as on coverage.
        const months = monthsBetween(point.gap_from, point.gap_to).slice(1, -1);
        if (months.length) return t("gapMonths", { months: covered.months(months) });
        return t("gap", { from: day(point.gap_from), to: day(point.gap_to) });
      }
      return point.day ? t("difference", { day: on }) : null;
    }
    const moved = { way: point.money_in ? "in" : "out", count: point.movements.length };
    if (point.transfer) return t("transfer", moved);
    if (point.category === "TO_CONFIRM") return t("unsaid", moved);
    return t("said", {
      ...moved,
      byPerson: point.by_person ? "yes" : "no",
      filed: point.account ? "yes" : "no",
      account: point.account ?? "",
    });
  };
}

/** The questions to the chat about one point, and about one payment of a payer: what the page shows of it, and what a
 * person wants to know. */
function useQuestions() {
  const t = useTranslations("home.question");
  const words = useSaid();
  const says = useSays();
  const { day } = useDates();
  return {
    ofPoint(point: Point) {
      const { name } = point;
      const said = says(point) ?? "";
      if (point.kind === "file") return t("file", { name, reason: words(point.reason ?? "") });
      if (point.kind === "account") return t("account", { name });
      if (point.kind === "holding") return t("holding", { name });
      if (point.kind === "note" || point.kind === "same") return t("note", { name, says: said });
      if (point.kind === "currency") return t("currency", { name, says: said });
      if (point.kind === "which_account") return t("whichAccount", { name, says: said });
      if (point.kind === "receipt") return t("receipt", { name, says: said });
      if (point.kind === "omitted" || point.kind === "filing") return t("balance", { name, says: said });
      const amount = money(point.amount!, point.currency!);
      if (point.kind === "difference") return t("difference", { name, amount, says: said });
      return t("payer", { way: point.money_in ? "in" : "out", name, amount, says: said });
    },
    ofPayment(point: Point, movement: Point["movements"][number]) {
      const amount = money(movement.amount, point.currency!);
      return t("payment", { way: point.money_in ? "in" : "out", amount, text: movement.text, day: day(movement.day) });
    },
  };
}

/** The way from a thing on the page to the chat. */
function Ask({ about, onAsk }: { about: string; onAsk: () => void }) {
  const t = useTranslations("home.point");
  return (
    <button type="button" className="text-xs text-accent" aria-label={t("askAbout", { about })} onClick={onAsk}>
      {t("ask")}
    </button>
  );
}

interface ChoiceProps {
  label: string;
  /** What the choice is about, as the field for the account names it. */
  about: string;
  moneyIn: boolean;
  value: string;
  /** The account of the category that the person named, if any. */
  account: string;
  /** A person's word stands here, and can be taken back. */
  byPerson: boolean;
  categories: Category[];
  disabled: boolean;
  /** `named`: the account of one's own that was picked with it. */
  onChoose: (category: string | null, named?: string) => void;
  onName: (account: string) => void;
  /** The name of the account is written: where each answer is given at once, it is given now. */
  onNamed?: () => void;
  /** What stands where nothing is said. */
  unsaid?: string;
}

/** What the money was: the categories that fit the way it went, and if wanted an account of one's own under it. */
export function CategoryChoice(props: ChoiceProps) {
  const { label, about, moneyIn, value, account, byPerson, categories, disabled, onChoose, onName } = props;
  const t = useTranslations("home.point");
  const names = useNames();
  const { onNamed, unsaid = t("toConfirm") } = props;
  const side = moneyIn ? "in" : "out";
  const [naming, setNaming] = useState(false);
  const known = useId();
  const chosen = categories.find((of) => of.code === value);
  const fitting = categories.filter((of) => of.side === side || of.side === "either" || of.code === value);
  // Money that came back from a seller lowers the spending that it came from.
  const givenBack = moneyIn ? categories.filter((of) => of.side === "out" && of.code !== value) : [];
  const text = !chosen || value === "TO_CONFIRM" ? unsaid : account || names.category(value);
  const select = (
    <CategoryPicker
      label={label}
      text={value === TAKE_BACK ? t("takeBack") : text}
      className="input max-w-full py-1 text-left text-xs"
      categories={fitting}
      givenBack={givenBack}
      value={choiceValue(value, account)}
      disabled={disabled}
      onTakeBack={byPerson && value !== TAKE_BACK ? () => onChoose(null) : undefined}
      onPick={(choice) => {
        const picked = choiceOf(choice);
        onChoose(picked.category, picked.account ?? undefined);
      }}
    />
  );
  return (
    <div className="flex flex-wrap items-center gap-2">
      {select}
      {chosen?.takes_account &&
        (naming || account ? (
          <>
            <input
              aria-label={t("accountOf", { about })}
              className="input min-w-0 py-1 text-xs"
              placeholder={t("accountName")}
              list={known}
              value={account}
              disabled={disabled}
              onChange={(event) => onName(event.target.value)}
              onBlur={onNamed}
              onKeyDown={(event) => event.key === "Enter" && onNamed?.()}
            />
            <datalist id={known}>
              {chosen.accounts.map((name) => (
                <option key={name} value={name} />
              ))}
            </datalist>
          </>
        ) : (
          <button type="button" className="text-xs text-accent" onClick={() => setNaming(true)}>
            {t("ownAccount")}
          </button>
        ))}
    </div>
  );
}

/** The accounts that can have paid, and the word that one of them paid a receipt. */
export interface PaidFrom {
  accounts: Account[];
  onPaid: (file_id: string, account_id: string) => void;
}

export function PaidBy({ point, paidFrom }: { point: Point; paidFrom: PaidFrom }) {
  const t = useTranslations("home.point");
  const create = useCreateAccount();
  const [adding, setAdding] = useState(false);
  // The account that holds the receipt itself is not one that paid it.
  const offered = paidFrom.accounts.filter(
    (of) => of.currency === point.currency && !of.file_ids.includes(point.file_id!),
  );
  const cash = t("cash");
  async function createAndPay(account: NewAccount) {
    const made = await create.mutateAsync(account).catch(() => null); // the form says what was wrong
    if (!made) return;
    setAdding(false); // it is there now, and is offered
    paidFrom.onPaid(point.file_id!, made.id);
  }
  function addAndPay(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void createAndPay(newAccountIn(event.currentTarget, point.currency!));
  }
  return (
    <form onSubmit={addAndPay} className="flex flex-wrap items-center gap-2 text-xs">
      <select
        aria-label={t("paidBy", { name: point.name })}
        className="input max-w-full py-1 text-xs"
        value={adding ? NEW_ACCOUNT : ""}
        onChange={(event) => {
          const chosen = event.target.value;
          setAdding(chosen === NEW_ACCOUNT);
          if (chosen === CASH) void createAndPay({ name: cash, type: "asset", currency: point.currency!, kind: "bank" });
          else if (chosen !== NEW_ACCOUNT) paidFrom.onPaid(point.file_id!, chosen);
        }}
      >
        <option value="" disabled>
          {t("whichPaid")}
        </option>
        {offered.map((of) => (
          <option key={of.id} value={of.id}>
            {of.name}
          </option>
        ))}
        {!offered.some((of) => of.name === cash) && <option value={CASH}>{cash}</option>}
        <option value={NEW_ACCOUNT}>{t("newAccount")}</option>
      </select>
      {adding && (
        <>
          <NewAccountFields of={point.name} />
          <button type="submit" disabled={create.isPending} className="btn-primary py-1 text-xs">
            {t("confirm")}
          </button>
        </>
      )}
      {create.error && <p role="alert">{create.error.message}</p>}
    </form>
  );
}

interface ListProps {
  /** Names the list in the tab: the answers that are chosen in it are kept under this, in either language. */
  id: string;
  label: string;
  points: Point[];
  categories: Category[];
  disabled: boolean;
  /** Give the answers. `saved` is called when the server has them. */
  onSay: (words: Word[], saved: () => void) => void;
  /** Ask the chat about a point or a payment. */
  onAsk: (question: string) => void;
  /** Where the list may hold a receipt. */
  paidFrom?: PaidFrom;
  /** A list of things to do: each shows one button, which opens its answers or leads to where they are given. */
  folded?: boolean;
}

/** What a person can answer of a record that waits, and the way to the record itself. A receipt is a row itself: it is
 * struck out, or said to be another payment than the line that looks like it. */
function LineAnswer({ point }: { point: Point }) {
  const t = useTranslations("home.point");
  const note = useTranslations("transactions.waiting");
  const { day } = useDates();
  const say = useSayOfTransaction(point.transaction_id!);
  const [correcting, setCorrecting] = useState(false);
  const [line] = point.movements;
  const answers: [string, Parameters<typeof say.mutate>[0]][] = point.receipt
    ? [
        [t("voidReceipt"), { aspect: "void", restore: false }],
        ...(point.reason === "alike"
          ? [[t("otherPayment"), { aspect: "alone" }] as [string, Parameters<typeof say.mutate>[0]]]
          : []),
      ]
    : [];
  return (
    <div className="space-y-1 text-xs">
      {point.receipt ? (
        line && (
          <p className="break-words">
            {t("onStatement", { day: day(line.day), text: line.text, amount: money(line.amount, point.currency!) })}
          </p>
        )
      ) : (
        <NoteLines point={point} busy={say.isPending} onSay={say.mutate} />
      )}
      {correcting && (
        <CorrectionForm
          amount={point.amount!}
          day={point.day!}
          busy={say.isPending}
          onSay={(said) =>
            say.mutateAsync(said).then(
              () => true,
              () => false,
            )
          }
          onClose={() => setCorrecting(false)}
        />
      )}
      <div className="flex flex-wrap items-center gap-2">
        {answers.map(([label, said], at) => (
          <button
            key={label}
            type="button"
            disabled={say.isPending}
            className={at === 0 ? "btn-primary py-1 text-xs" : "btn-secondary py-1 text-xs"}
            onClick={() => say.mutate(said)}
          >
            {label}
          </button>
        ))}
        {point.kind === "note" && !point.receipt && !correcting && (
          <button type="button" className="btn-secondary py-1 text-xs" onClick={() => setCorrecting(true)}>
            {note("correct")}
          </button>
        )}
        <Link href={`/transactions/${point.transaction_id}`} className="text-accent">
          {t("open")}
        </Link>
      </div>
      {say.error && <p role="alert">{say.error.message}</p>}
    </div>
  );
}

/** The page on which a person acts on a point, where that is another one. */
function place(point: Point) {
  if (point.kind === "note" || point.kind === "same") return `/transactions/${point.transaction_id}`;
  if (point.account_id) return "/accounts";
  return point.file_id ? `/files/${point.file_id}` : null;
}

/** What an answer that is not yet saved is kept under. A payer is who it is, not its latest row, which a newer payment
 * changes; one payment is its row. */
const ofPayer = (point: Point) => `true ${point.money_in} ${point.payer}`;
const ofPayment = (row_id: string) => `false ${row_id}`;

/** The answers of these that would change something: the payer or payment is listed, and says something else. Each is
 * given on the row that is listed now. */
function pending(words: Record<string, Word>, points: Point[]): Record<string, Word> {
  const answers: Record<string, Word> = {};
  for (const point of points) {
    if (point.kind === "note" || point.kind === "same") continue; // no payer is judged there
    const listed = point.movements.map((of) => [ofPayment(of.row_id), of.row_id, of.by_person] as const);
    const payer = point.row_id ? ([[ofPayer(point), point.row_id, point.by_person]] as const) : [];
    for (const [key, row_id, byPerson] of [...payer, ...listed]) {
      const word = words[key];
      if (!word) continue;
      const changes =
        word.category === null
          ? byPerson
          : word.category !== point.category || (word.account ?? "") !== (point.account ?? "");
      if (changes) answers[key] = { ...word, row_id };
    }
  }
  return answers;
}

/** The points that are dealt with on the page of the thing. The list itself answers each other one: a new kind shows
 * what it can answer without being named here. */
const ELSEWHERE: Point["kind"][] = ["file", "difference", "account", "holding"];

interface AnswersProps {
  point: Point;
  folded?: boolean;
  /** An answer is chosen for it and not saved: it is shown, so that the person sees what is about to be saved. */
  unsaved: boolean;
  /** The way to the chat, which goes with the answers. */
  ask: React.ReactNode;
  children: React.ReactNode;
}

/** What can be answered of one point. In a list of things to do it is behind the one button of the point; a point that
 * is dealt with on another page has a button that leads there. */
function Answers({ point, folded, unsaved, ask, children }: AnswersProps) {
  const t = useTranslations("home.point");
  const [opened, setOpened] = useState<boolean>();
  if (!folded) return children;
  if (ELSEWHERE.includes(point.kind)) {
    const to = place(point);
    return (
      to && (
        <Link href={to} className="btn-secondary inline-flex items-center py-1 text-sm">
          {t("go")}
        </Link>
      )
    );
  }
  const open = opened ?? unsaved;
  return (
    <>
      <button type="button" aria-expanded={open} className="btn-secondary py-1 text-sm" onClick={() => setOpened(!open)}>
        {t(point.row_id && point.kind !== "note" ? "sayWhat" : "answer")}
      </button>
      {open && (
        <div className="space-y-1">
          {children}
          <p>{ask}</p>
        </div>
      )}
    </>
  );
}

/** Which row of a list a point is. A list that is read again keeps a row, and what is open on it, by this: a payer's
 * printed name and latest row change when a newer payment gets into the books, who it is does not. */
export const keyOf = (point: Point) =>
  JSON.stringify([
    point.kind,
    ...(point.payer === null ? [point.row_id, point.name] : [point.payer, point.money_in, point.transfer]),
    point.file_id,
    point.account_id,
    point.currency,
    point.day,
    point.category,
    point.account,
    point.reason,
    point.balance_name,
  ]);

/** The list, and the answers that are chosen and not yet saved: they are given at once. */
export function PointList({ id, label, points, categories, disabled, onSay, onAsk, paidFrom, folded }: ListProps) {
  const t = useTranslations("home.point");
  const says = useSays();
  const questions = useQuestions();
  const { day } = useDates();
  // Kept with the tab until they are saved or discarded: a look at another page, or a reload, loses none.
  const kept = `chosen ${id}`;
  const [words, setChosen] = useState<Record<string, Word>>(() => JSON.parse(sessionStorage.getItem(kept) ?? "{}"));
  useEffect(() => sessionStorage.setItem(kept, JSON.stringify(words)), [kept, words]);
  const chosen = pending(words, points); // one kept from before may no longer be an answer
  const count = Object.keys(chosen).length;

  /** One choice: of a payer or of one payment, with what it shows as long as it is not saved. */
  function choice(row_id: string, point: Point | null, saved: { category: string; account: string }) {
    const key = point ? ofPayer(point) : ofPayment(row_id);
    const word = chosen[key];
    const value = word ? (word.category ?? TAKE_BACK) : saved.category;
    const account = word ? (word.account ?? "") : saved.account;
    // What is saved already is no answer to give.
    const keep = (category: string | null, name: string) =>
      setChosen((all) => {
        const next = { ...all };
        if (category === saved.category && name === saved.account) delete next[key];
        else next[key] = { row_id, for_payer: point !== null, category: category as Word["category"], account: name || null };
        return next;
      });
    return {
      categories,
      disabled,
      value,
      account,
      // Another category has its own accounts: the name goes with the one that it was given under.
      onChoose: (category: string | null, named?: string) =>
        keep(category, named ?? (category === saved.category ? saved.account : "")),
      onName: (name: string) => keep(value, name),
    };
  }

  return (
    <div className="space-y-3">
      <ul aria-label={label} className={folded ? "space-y-2" : "card divide-y"}>
        {points.map((point) => {
          const ask = <Ask about={point.name} onAsk={() => onAsk(questions.ofPoint(point))} />;
          const unsaved = [ofPayer(point), ...point.movements.map((of) => ofPayment(of.row_id))].some((of) => chosen[of]);
          return (
            <li
              key={keyOf(point)}
              className={folded ? "card card-action space-y-1 px-3.5 py-3 text-sm" : "space-y-1 px-4 py-3 text-sm"}
            >
              <div className="flex items-start justify-between gap-3">
                <p className={`min-w-0 break-words ${folded ? "text-base font-bold" : "font-medium"}`}>
                  {place(point) ? (
                    <Link href={place(point)!} className="hover:underline">
                      {point.name}
                    </Link>
                  ) : (
                    point.name
                  )}
                </p>
                {!folded && point.amount && point.currency && (
                  <span className="shrink-0 tabular-nums">{money(point.amount, point.currency)}</span>
                )}
              </div>
              {folded && point.amount && point.currency && (
                <p className="text-[22px] font-bold tabular-nums">{money(point.amount, point.currency)}</p>
              )}
              <p className="break-words text-xs text-content-muted">
                {says(point)} {(!folded || ELSEWHERE.includes(point.kind)) && ask}
              </p>
              <Answers point={point} folded={folded} unsaved={unsaved} ask={ask}>
                {point.kind === "receipt" && paidFrom && <PaidBy point={point} paidFrom={paidFrom} />}
                {(point.kind === "currency" || point.kind === "which_account") && (
                  <FileQuestions fileId={point.file_id!} name={point.name} asks={[point.kind]} />
                )}
                {(point.kind === "note" || point.kind === "same") && <LineAnswer point={point} />}
                {point.kind === "omitted" && <OmittedAnswer accountId={point.account_id!} answered={false} />}
                {point.kind === "filing" && (
                  <FilingAnswer accountId={point.account_id!} name={point.balance_name!} how={point.reason!} />
                )}
                {point.kind !== "note" && point.row_id && (
                  <CategoryChoice
                    {...choice(point.row_id, point, { category: point.category!, account: point.account ?? "" })}
                    label={t("categoryOf", { name: point.name })}
                    about={point.name}
                    moneyIn={Boolean(point.money_in)}
                    byPerson={point.by_person}
                  />
                )}
                {point.kind !== "note" && point.kind !== "same" && point.movements.length > 0 && (
                  <details>
                    <summary className="cursor-pointer text-xs text-accent">{t("each")}</summary>
                    <ul aria-label={t("eachOf", { name: point.name })} className="mt-1 space-y-2">
                      {point.movements.map((movement) => (
                        <li key={movement.row_id} className="space-y-1 text-xs">
                          <div className="flex items-start justify-between gap-3">
                            <span className="min-w-0 break-words">
                              {day(movement.day)} · {movement.text}
                              {movement.picture && ` · ${movement.picture}`}{" "}
                              <Ask
                                about={`${day(movement.day)} ${movement.text}`}
                                onAsk={() => onAsk(questions.ofPayment(point, movement))}
                              />
                            </span>
                            <span className="shrink-0 tabular-nums">{money(movement.amount, point.currency!)}</span>
                          </div>
                          <CategoryChoice
                            {...choice(movement.row_id, null, { category: point.category!, account: point.account ?? "" })}
                            label={t("categoryOf", { name: `${day(movement.day)} ${movement.text}` })}
                            about={`${day(movement.day)} ${movement.text}`}
                            moneyIn={Boolean(point.money_in)}
                            byPerson={movement.by_person}
                          />
                        </li>
                      ))}
                    </ul>
                  </details>
                )}
              </Answers>
            </li>
          );
        })}
      </ul>
      {count > 0 && (
        <div className="card sticky bottom-[var(--bar-clear)] flex items-center justify-end gap-2 p-3 md:bottom-3">
          <button type="button" className="btn-secondary text-sm" onClick={() => setChosen({})}>
            {t("discard")}
          </button>
          <button
            type="button"
            className="btn-primary text-sm"
            disabled={disabled}
            onClick={() => onSay(Object.values(chosen), () => setChosen({}))}
          >
            {t("save", { count })}
          </button>
        </div>
      )}
    </div>
  );
}
