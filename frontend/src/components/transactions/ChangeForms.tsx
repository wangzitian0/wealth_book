// What a person can say of a transaction, or of one of its rows.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { PickTree } from "@/components/PickTree";
import { choiceOf, NodeOptions, useCategoryPicks } from "@/components/books/NodeOptions";
import { useAccountLabel } from "@/components/journal/accountLabel";
import { ErrorAlert } from "@/components/ui";
import { type Account, type Category, type ChangeSaid, useCreateAccount } from "@/lib/api/queries";
import { useNames } from "@/lib/names";

interface Sends {
  busy: boolean;
  onSay: (said: ChangeSaid) => Promise<boolean>;
  onClose: () => void;
}

/** The categories that money going this way can be of. */
export function offered(categories: Category[], moneyIn: boolean) {
  return categories.filter((of) => of.code !== "TO_CONFIRM" && (of.side === "either" || of.side === (moneyIn ? "in" : "out")));
}

export function CategorySelect({
  label,
  categories,
  value,
  onChange,
}: {
  label: string;
  categories: Category[];
  value: string;
  onChange: (choice: string) => void;
}) {
  const t = useTranslations("transactions");
  const { category } = useNames();
  return (
    <select aria-label={label} className="input min-w-0 flex-1 py-1 text-sm" value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="" disabled>
        {t("forms.chooseCategory")}
      </option>
      {categories.map((of) => (
        <option key={of.code} value={of.code}>
          {category(of.code)}
        </option>
      ))}
      <NodeOptions offered={categories} />
    </select>
  );
}

export function CategoryForm({
  categories,
  moneyIn,
  payer,
  split,
  busy,
  onSay,
  onClose,
}: Sends & { categories: Category[]; moneyIn: boolean; payer: boolean; split: boolean }) {
  const t = useTranslations("transactions");
  const [choice, setChoice] = useState("");
  const [forPayer, setForPayer] = useState(false);
  const picks = useCategoryPicks(offered(categories, moneyIn));
  return (
    <form
      aria-label={t("forms.changeCategory")}
      className="space-y-2"
      onSubmit={async (event) => {
        event.preventDefault();
        if (choice && (await onSay({ aspect: "category", ...choiceOf(choice), for_payer: forPayer }))) onClose();
      }}
    >
      {split && <p className="alert-warning">{t("forms.endsSplit")}</p>}
      <div role="group" aria-label={t("forms.category")}>
        <PickTree nodes={picks} value={choice} onPick={setChoice} />
      </div>
      {payer && (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" checked={forPayer} onChange={(event) => setForPayer(event.target.checked)} />
          {t("forms.forPayer")}
        </label>
      )}
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !choice} className="btn-primary py-1 text-sm">
          {t("common.save")}
        </button>
        <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}

export interface Share {
  choice: string; // as `NodeOptions` says one, "" before one is chosen
  amount: string;
}

/** An amount as ten-thousandths, so that what a split leaves adds up exactly. */
const units = (amount: string) => Math.round(Number(amount) * 10_000);

export function SplitForm({
  rowId,
  categories,
  moneyIn,
  amount,
  now = [],
  busy,
  onSay,
  onClose,
}: Sends & { rowId?: string; categories: Category[]; moneyIn: boolean; amount: string; now?: Share[] }) {
  const t = useTranslations("transactions");
  // A split starts from the parts that there are, with room for one more.
  const [shares, setShares] = useState<Share[]>(() =>
    now.length > 1 ? [...now, { choice: "", amount: "" }] : [{ choice: "", amount: "" }, { choice: "", amount: "" }],
  );
  // The only sum that a page makes: what is left while a split is typed. The server does the split.
  const left = units(amount) - shares.reduce((sum, of) => sum + (Number(of.amount) > 0 ? units(of.amount) : 0), 0);
  // A part that is left empty altogether is no part.
  const filled = shares.filter((of) => of.choice || of.amount);
  const ready = filled.length > 0 && filled.every((of) => of.choice && Number(of.amount) > 0);
  const change = (at: number, changes: Partial<Share>) =>
    setShares(shares.map((of, index) => (index === at ? { ...of, ...changes } : of)));
  return (
    <form
      aria-label={t("forms.split")}
      className="space-y-2"
      onSubmit={async (event) => {
        event.preventDefault();
        if (!ready) return;
        const said = filled.map((of) => ({ ...choiceOf(of.choice), amount: of.amount }));
        if (await onSay({ aspect: "split", shares: said, row_id: rowId })) onClose();
      }}
    >
      {shares.map((share, at) => (
        <div key={at} className="flex gap-2">
          <CategorySelect
            label={t("forms.partCategory", { part: at + 1 })}
            categories={offered(categories, moneyIn)}
            value={share.choice}
            onChange={(choice) => change(at, { choice })}
          />
          <input
            aria-label={t("forms.partAmount", { part: at + 1 })}
            className="input w-28 py-1 text-right text-sm tabular-nums"
            inputMode="decimal"
            placeholder={t("common.amount")}
            value={share.amount}
            onChange={(event) => change(at, { amount: event.target.value.trim() })}
          />
        </div>
      ))}
      <button
        type="button"
        className="btn-secondary py-1 text-xs"
        onClick={() => setShares([...shares, { choice: "", amount: "" }])}
      >
        {t("forms.addPart")}
      </button>
      {left !== 0 && (
        <p className="text-xs text-content-muted">
          {left > 0 ? t("forms.left", { amount: String(left / 10_000) }) : t("forms.over", { amount: String(-left / 10_000) })}
        </p>
      )}
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !ready} className="btn-primary py-1 text-sm">
          {t("common.save")}
        </button>
        <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}

const KINDS = ["remark", "receipt"] as const;

/** What a receipt said, or a few words, kept with the movement of a row. It counts no money. */
export function RemarkForm({ rowId, hint, busy, onSay, onClose }: Sends & { rowId?: string; hint: string }) {
  const t = useTranslations("transactions");
  const [kind, setKind] = useState<(typeof KINDS)[number]>("remark");
  const [text, setText] = useState("");
  const [amount, setAmount] = useState("");
  const ready = text.trim() !== "" && (amount === "" || Number(amount) > 0);
  return (
    <form
      aria-label={t("remark.add")}
      className="space-y-2"
      onSubmit={async (event) => {
        event.preventDefault();
        const said = { aspect: "remark", kind, text: text.trim(), amount: amount || null, row_id: rowId } as const;
        if (ready && (await onSay(said))) onClose();
      }}
    >
      <div className="flex gap-2">
        <select
          aria-label={t("remark.kind")}
          className="input py-1 text-sm"
          value={kind}
          onChange={(event) => setKind(event.target.value as (typeof KINDS)[number])}
        >
          {KINDS.map((of) => (
            <option key={of} value={of}>
              {t(`remark.${of}`)}
            </option>
          ))}
        </select>
        <input
          aria-label={t("remark.amount")}
          className="input min-w-0 flex-1 py-1 text-right text-sm tabular-nums"
          inputMode="decimal"
          placeholder={t("remark.amount")}
          value={amount}
          onChange={(event) => setAmount(event.target.value.trim())}
        />
      </div>
      <input
        aria-label={t("remark.text")}
        className="input w-full py-1 text-sm"
        maxLength={500}
        placeholder={t("remark.text")}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <p className="text-xs text-content-muted">{hint}</p>
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !ready} className="btn-primary py-1 text-sm">
          {t("common.save")}
        </button>
        <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}

/** A picture kept with a movement, as of a receipt or of what was bought. It counts no money. */
export function PhotoForm({
  hint,
  busy,
  onSend,
  onClose,
}: Pick<Sends, "busy" | "onClose"> & { hint: string; onSend: (file: File, text: string) => Promise<boolean> }) {
  const t = useTranslations("transactions");
  const [file, setFile] = useState<File | null>(null);
  const [text, setText] = useState("");
  return (
    <form
      aria-label={t("photo.add")}
      className="space-y-2"
      onSubmit={async (event) => {
        event.preventDefault();
        if (file && (await onSend(file, text.trim()))) onClose();
      }}
    >
      <input
        type="file"
        accept="image/png,image/jpeg"
        aria-label={t("photo.file")}
        className="block w-full text-sm"
        onChange={(event) => setFile(event.target.files?.[0] ?? null)}
      />
      <input
        aria-label={t("remark.text")}
        className="input w-full py-1 text-sm"
        maxLength={500}
        placeholder={t("photo.text")}
        value={text}
        onChange={(event) => setText(event.target.value)}
      />
      <p className="text-xs text-content-muted">{hint}</p>
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !file} className="btn-primary py-1 text-sm">
          {t("common.save")}
        </button>
        <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}

/** A value of the list of cash accounts that stands for one that is not there yet. */
const NEW = "new";

/** The cash account that the money of a withdrawal went to; one can be made here. */
export function CashForm({
  rowId,
  currency,
  accounts,
  busy,
  onSay,
  onClose,
}: Sends & { rowId: string; currency: string; accounts: Account[] }) {
  const accountLabel = useAccountLabel();
  const t = useTranslations("transactions");
  const create = useCreateAccount();
  // The accounts of money that the person made, in the money of the line.
  const offered = accounts.filter((of) => of.made && of.active && of.type === "asset" && of.currency === currency);
  const [chosen, setChosen] = useState(offered[0]?.id ?? NEW);
  return (
    <form
      aria-label={t("cash.open")}
      className="space-y-2"
      onSubmit={async (event) => {
        event.preventDefault();
        const id =
          chosen === NEW
            ? (await create.mutateAsync({ name: t("cash.name", { currency }), type: "asset", currency })).id
            : chosen;
        if (await onSay({ aspect: "cash", account_id: id, row_id: rowId })) onClose();
      }}
    >
      <p className="text-xs text-content-muted">{t("cash.explain")}</p>
      <select
        aria-label={t("cash.account")}
        className="input w-full py-1 text-sm"
        value={chosen}
        onChange={(event) => setChosen(event.target.value)}
      >
        {offered.map((of) => (
          <option key={of.id} value={of.id}>
            {accountLabel(of)}
          </option>
        ))}
        <option value={NEW}>{t("cash.new", { currency })}</option>
      </select>
      {create.error && <ErrorAlert message={create.error.message} />}
      <div className="flex gap-2">
        <button type="submit" disabled={busy || create.isPending} className="btn-primary py-1 text-sm">
          {t("common.save")}
        </button>
        <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}

/** The amount or the day of a row that was read wrong, or of a note that was typed wrong: then no row is named. */
export function CorrectionForm({
  rowId,
  amount,
  day,
  busy,
  onSay,
  onClose,
}: Sends & { rowId?: string; amount: string; day: string }) {
  const t = useTranslations("transactions");
  const [newAmount, setAmount] = useState(amount);
  const [newDay, setDay] = useState(day);
  return (
    <form
      aria-label={t("forms.correction")}
      className="space-y-2"
      onSubmit={async (event) => {
        event.preventDefault();
        if (newAmount !== amount && !(await onSay({ aspect: "amount", amount: newAmount, row_id: rowId }))) return;
        if (newDay !== day && !(await onSay({ aspect: "day", day: newDay, row_id: rowId }))) return;
        onClose();
      }}
    >
      <div className="flex gap-2">
        <input
          aria-label={t("common.amount")}
          className="input w-32 py-1 text-right text-sm tabular-nums"
          inputMode="decimal"
          value={newAmount}
          onChange={(event) => setAmount(event.target.value.trim())}
        />
        <input
          aria-label={t("common.date")}
          type="date"
          className="input py-1 text-sm"
          value={newDay}
          onChange={(event) => setDay(event.target.value)}
        />
      </div>
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !(Number(newAmount) > 0) || !newDay} className="btn-primary py-1 text-sm">
          {t("common.save")}
        </button>
        <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
          {t("common.cancel")}
        </button>
      </div>
    </form>
  );
}
