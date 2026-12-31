import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { FileQuestions } from "@/components/files/FileQuestions";
import { NEW_ACCOUNT, newAccountIn, NewAccountFields } from "@/components/files/NewAccount";
import { type Account, type Category, type Point, useCreateAccount, useSayOfTransaction, type Word } from "@/lib/api/queries";
import { money } from "@/lib/format";
import { categoryName, chineseDay as day } from "@/lib/words";

const TAKE_BACK = "take back";

/** What is said about one thing, in words. */
export function says(point: Point) {
  if (point.kind === "note") {
    const what = point.receipt ? "这张收据" : "你记的这一笔";
    const noted = point.day ? `${what}（${day(point.day)}）` : what;
    const why = point.reason === "covered" ? "账单列全了那天的钱，没有一行对得上" : "账单里有一行很像它";
    return `${noted}：${why}。你回答之前它不计入任何报表。`;
  }
  // A file that could not be read, or a list of holdings that does not add up, says why itself.
  if (point.reason) return point.reason;
  if (point.kind === "account") return "说一下这是什么账户。";
  if (point.kind === "holding") return "没有价格，所以不在合计里。";
  if (point.kind === "currency") return `文件里没写币种，金额先按 ${point.currency} 算。`;
  if (point.kind === "which_account") return "看不出它是哪个账户的。";
  if (point.kind === "receipt") {
    const paid = point.day ? `${day(point.day)}的一张收据` : "一张收据";
    return `${paid}，账单里没有这笔付款。说一下是哪个账户付的。`;
  }
  if (point.kind === "difference") {
    if (point.gap_from && point.gap_to) return `${day(point.gap_from)}到${day(point.gap_to)}没有账单覆盖。`;
    return point.day ? `账单里的流水加起来对不上${day(point.day)}印的余额。` : null;
  }
  const moved = `${point.money_in ? "收到" : "付出"} ${point.movements.length} 次`;
  if (point.transfer) return `${moved}，是自己账户之间的。`;
  if (point.category === "TO_CONFIRM") return `${moved}，没有文件说是干什么的。`;
  const where = point.account ? `记在你的账户 ${point.account}。` : "";
  return `${moved}。${point.by_person ? "你定过它是什么。" : ""}${where}`;
}

/** The question to the chat about one point: what the page shows of it, and what a person wants to know. */
function questionOfPoint(point: Point) {
  if (point.kind === "file") return `文件“${point.name}”出了什么问题，我该怎么办？${point.reason}`;
  if (point.kind === "account") return `账户“${point.name}”是什么账户？`;
  if (point.kind === "holding") return `“${point.name}”为什么不在合计里，我该怎么办？`;
  if (point.kind === "note") return `“${point.name}”为什么不在报表里，我该怎么办？${says(point)}`;
  if (point.kind === "currency") return `“${point.name}”的金额是什么币种？${says(point)}`;
  if (point.kind === "which_account") return `文件“${point.name}”是哪个账户的？${says(point)}`;
  if (point.kind === "receipt") return `“${point.name}”这张收据是哪个账户付的？${says(point)}`;
  const amount = money(point.amount!, point.currency!);
  if (point.kind === "difference") return `“${point.name}”为什么对不平（${amount}）？${says(point)}`;
  const way = point.money_in ? "从" : "给";
  return `${way}“${point.name}”的钱一共 ${amount}，是什么？${says(point)}该归哪一类？`;
}

/** The same about one payment of a payer. */
function questionOfPayment(point: Point, movement: Point["movements"][number]) {
  const amount = money(movement.amount, point.currency!);
  const moved = point.money_in ? "收到" : "付出";
  return `${day(movement.day)}${moved}的 ${amount}“${movement.text}”是什么？该归哪一类？`;
}

/** The way from a thing on the page to the chat. */
function Ask({ about, onAsk }: { about: string; onAsk: () => void }) {
  return (
    <button type="button" className="text-xs text-accent" aria-label={`问一下 ${about}`} onClick={onAsk}>
      问一下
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
  onChoose: (category: string | null) => void;
  onName: (account: string) => void;
  /** The name of the account is written: where each answer is given at once, it is given now. */
  onNamed?: () => void;
  /** What stands where nothing is said. */
  unsaid?: string;
}

/** What the money was: the categories that fit the way it went, and if wanted an account of one's own under it. */
export function CategoryChoice(props: ChoiceProps) {
  const { label, about, moneyIn, value, account, byPerson, categories, disabled, onChoose, onName } = props;
  const { onNamed, unsaid = "待确认" } = props;
  const side = moneyIn ? "in" : "out";
  const [naming, setNaming] = useState(false);
  const known = useId();
  const chosen = categories.find((of) => of.code === value);
  const fitting = categories.filter((of) => of.side === side || of.side === "either" || of.code === value);
  // Money that came back from a seller lowers the spending that it came from.
  const givenBack = moneyIn ? categories.filter((of) => of.side === "out" && of.code !== value) : [];
  const option = (of: Category) => (
    <option key={of.code} value={of.code} title={of.meaning}>
      {categoryName(of.code)}
    </option>
  );
  const select = (
    <select
      aria-label={label}
      className="input max-w-full py-1 text-xs"
      value={value}
      disabled={disabled}
      onChange={(event) => onChoose(event.target.value === TAKE_BACK ? null : event.target.value)}
    >
      <option value="TO_CONFIRM" disabled>
        {unsaid}
      </option>
      {fitting.map(option)}
      {givenBack.length > 0 && <optgroup label="退回的支出">{givenBack.map(option)}</optgroup>}
      {byPerson && <option value={TAKE_BACK}>撤销我的回答</option>}
    </select>
  );
  return (
    <div className="flex flex-wrap items-center gap-2">
      {select}
      {chosen?.takes_account &&
        (naming || account ? (
          <>
            <input
              aria-label={`${about} 的账户`}
              className="input min-w-0 py-1 text-xs"
              placeholder="账户名"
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
            记到我自己的账户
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

function PaidBy({ point, paidFrom }: { point: Point; paidFrom: PaidFrom }) {
  const create = useCreateAccount();
  const [adding, setAdding] = useState(false);
  // The account that holds the receipt itself is not one that paid it.
  const offered = paidFrom.accounts.filter(
    (of) => of.currency === point.currency && !of.file_ids.includes(point.file_id!),
  );
  async function addAndPay(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const account = newAccountIn(event.currentTarget, point.currency!);
    const made = await create.mutateAsync(account).catch(() => null); // the form says what was wrong
    if (!made) return;
    setAdding(false); // it is there now, and is offered
    paidFrom.onPaid(point.file_id!, made.id);
  }
  return (
    <form onSubmit={addAndPay} className="flex flex-wrap items-center gap-2 text-xs">
      <select
        aria-label={`${point.name} 是哪个账户付的`}
        className="input max-w-full py-1 text-xs"
        value={adding ? NEW_ACCOUNT : ""}
        onChange={(event) => {
          setAdding(event.target.value === NEW_ACCOUNT);
          if (event.target.value !== NEW_ACCOUNT) paidFrom.onPaid(point.file_id!, event.target.value);
        }}
      >
        <option value="" disabled>
          哪个账户付的？
        </option>
        {offered.map((of) => (
          <option key={of.id} value={of.id}>
            {of.name}
          </option>
        ))}
        <option value={NEW_ACCOUNT}>新建账户…</option>
      </select>
      {adding && (
        <>
          <NewAccountFields of={point.name} />
          <button type="submit" disabled={create.isPending} className="btn-primary py-1 text-xs">
            确定
          </button>
        </>
      )}
      {create.error && <p role="alert">{create.error.message}</p>}
    </form>
  );
}

interface ListProps {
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
}

/** What a person can answer of a record that waits, and the way to the record itself. A receipt is a row itself: it is
 * struck out, or said to be another payment than the line that looks like it. */
function LineAnswer({ point }: { point: Point }) {
  const say = useSayOfTransaction(point.transaction_id!);
  const [line] = point.movements;
  const answers: [string, Parameters<typeof say.mutate>[0]][] = point.receipt
    ? [
        ["作废这张收据", { aspect: "void", restore: false }],
        ...(point.reason === "alike"
          ? [["是另一笔付款", { aspect: "alone" }] as [string, Parameters<typeof say.mutate>[0]]]
          : []),
      ]
    : line
      ? [
          ["就是这一行", { aspect: "pair", row_id: line.row_id, same: true }],
          ["是另一笔付款", { aspect: "pair", row_id: line.row_id, same: false }],
        ]
      : [];
  return (
    <div className="space-y-1 text-xs">
      {line && (
        <p className="break-words">
          账单上：{day(line.day)} · {line.text} · {money(line.amount, point.currency!)}
        </p>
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
        <Link href={`/transactions/${point.transaction_id}`} className="text-accent">
          打开
        </Link>
      </div>
      {say.error && <p role="alert">{say.error.message}</p>}
    </div>
  );
}

/** The page on which a person acts on a point, where that is another one. */
function place(point: Point) {
  if (point.kind === "note") return `/transactions/${point.transaction_id}`;
  if (point.account_id) return "/accounts";
  return point.file_id ? `/files/${point.file_id}` : null;
}

/** The answers of these that would change something: the payer or payment is listed, and says something else. */
function pending(words: Record<string, Word>, points: Point[]): Record<string, Word> {
  const listed = new Map<string, { category: string; account: string; byPerson: boolean }>();
  for (const point of points) {
    const said = { category: point.category!, account: point.account ?? "" };
    if (point.kind === "note") continue; // no payer is judged there
    if (point.row_id) listed.set(`true ${point.row_id}`, { ...said, byPerson: point.by_person });
    for (const movement of point.movements) {
      listed.set(`false ${movement.row_id}`, { ...said, byPerson: movement.by_person });
    }
  }
  return Object.fromEntries(
    Object.entries(words).filter(([key, word]) => {
      const now = listed.get(key);
      if (!now) return false;
      if (word.category === null) return now.byPerson;
      return word.category !== now.category || (word.account ?? "") !== now.account;
    }),
  );
}

/** The list, and the answers that are chosen and not yet saved: they are given at once. */
export function PointList({ label, points, categories, disabled, onSay, onAsk, paidFrom }: ListProps) {
  // Kept with the tab until they are saved or discarded: a look at another page, or a reload, loses none.
  const kept = `chosen ${label}`;
  const [words, setChosen] = useState<Record<string, Word>>(() => JSON.parse(sessionStorage.getItem(kept) ?? "{}"));
  useEffect(() => sessionStorage.setItem(kept, JSON.stringify(words)), [kept, words]);
  const chosen = pending(words, points); // one kept from before may no longer be an answer
  const count = Object.keys(chosen).length;

  /** One choice: of a payer or of one payment, with what it shows as long as it is not saved. */
  function choice(row_id: string, for_payer: boolean, saved: { category: string; account: string }) {
    const key = `${for_payer} ${row_id}`;
    const word = chosen[key];
    const value = word ? (word.category ?? TAKE_BACK) : saved.category;
    const account = word ? (word.account ?? "") : saved.account;
    // What is saved already is no answer to give.
    const keep = (category: string | null, name: string) =>
      setChosen((all) => {
        const next = { ...all };
        if (category === saved.category && name === saved.account) delete next[key];
        else next[key] = { row_id, for_payer, category: category as Word["category"], account: name || null };
        return next;
      });
    return {
      categories,
      disabled,
      value,
      account,
      // Another category has its own accounts: the name goes with the one that it was given under.
      onChoose: (category: string | null) => keep(category, category === saved.category ? saved.account : ""),
      onName: (name: string) => keep(value, name),
    };
  }

  return (
    <div className="space-y-3">
      <ul aria-label={label} className="card divide-y">
        {points.map((point) => (
          <li
            key={[point.kind, point.file_id, point.account_id, point.row_id, point.name, point.currency, point.day, point.category, point.account, point.reason].join(" ")}
            className="space-y-1 px-4 py-3 text-sm"
          >
            <div className="flex items-start justify-between gap-3">
              <p className="min-w-0 break-words font-medium">
                {place(point) ? (
                  <Link href={place(point)!} className="hover:underline">
                    {point.name}
                  </Link>
                ) : (
                  point.name
                )}
              </p>
              {point.amount && point.currency && (
                <span className="shrink-0 tabular-nums">{money(point.amount, point.currency)}</span>
              )}
            </div>
            <p className="break-words text-xs text-content-muted">
              {says(point)} <Ask about={point.name} onAsk={() => onAsk(questionOfPoint(point))} />
            </p>
            {point.kind === "receipt" && paidFrom && <PaidBy point={point} paidFrom={paidFrom} />}
            {(point.kind === "currency" || point.kind === "which_account") && (
              <FileQuestions fileId={point.file_id!} name={point.name} asks={[point.kind]} />
            )}
            {point.kind === "note" && <LineAnswer point={point} />}
            {point.kind !== "note" && point.row_id && (
              <CategoryChoice
                {...choice(point.row_id, true, { category: point.category!, account: point.account ?? "" })}
                label={`${point.name} 的分类`}
                about={point.name}
                moneyIn={Boolean(point.money_in)}
                byPerson={point.by_person}
              />
            )}
            {point.kind !== "note" && point.movements.length > 0 && (
              <details>
                <summary className="cursor-pointer text-xs text-accent">逐笔看</summary>
                <ul aria-label={`${point.name} 的每一笔`} className="mt-1 space-y-2">
                  {point.movements.map((movement) => (
                    <li key={movement.row_id} className="space-y-1 text-xs">
                      <div className="flex items-start justify-between gap-3">
                        <span className="min-w-0 break-words">
                          {day(movement.day)} · {movement.text}
                          {movement.picture && ` · ${movement.picture}`}{" "}
                          <Ask
                            about={`${day(movement.day)} ${movement.text}`}
                            onAsk={() => onAsk(questionOfPayment(point, movement))}
                          />
                        </span>
                        <span className="shrink-0 tabular-nums">{money(movement.amount, point.currency!)}</span>
                      </div>
                      <CategoryChoice
                        {...choice(movement.row_id, false, { category: point.category!, account: point.account ?? "" })}
                        label={`${day(movement.day)} ${movement.text} 的分类`}
                        about={`${day(movement.day)} ${movement.text}`}
                        moneyIn={Boolean(point.money_in)}
                        byPerson={movement.by_person}
                      />
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </li>
        ))}
      </ul>
      {count > 0 && (
        <div className="card sticky bottom-14 flex items-center justify-end gap-2 p-3 md:bottom-3">
          <button type="button" className="btn-secondary text-sm" onClick={() => setChosen({})}>
            放弃
          </button>
          <button
            type="button"
            className="btn-primary text-sm"
            disabled={disabled}
            onClick={() => onSay(Object.values(chosen), () => setChosen({}))}
          >
            保存 {count} 个回答
          </button>
        </div>
      )}
    </div>
  );
}
