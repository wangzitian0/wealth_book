// What a person can say of a transaction, or of one of its rows.

import { useState } from "react";

import type { Category, ChangeSaid } from "@/lib/api/queries";
import { categoryName } from "@/lib/words";

interface Sends {
  busy: boolean;
  onSay: (said: ChangeSaid) => Promise<boolean>;
  onClose: () => void;
}

/** The categories that money going this way can be of. */
function offered(categories: Category[], moneyIn: boolean) {
  return categories.filter((of) => of.code !== "TO_CONFIRM" && (of.side === "either" || of.side === (moneyIn ? "in" : "out")));
}

function CategorySelect({
  label,
  categories,
  value,
  onChange,
}: {
  label: string;
  categories: Category[];
  value: string;
  onChange: (code: Category["code"]) => void;
}) {
  return (
    <select aria-label={label} className="input min-w-0 flex-1 py-1 text-sm" value={value} onChange={(event) => onChange(event.target.value as Category["code"])}>
      <option value="" disabled>
        选一个科目
      </option>
      {categories.map((of) => (
        <option key={of.code} value={of.code}>
          {categoryName(of.code)}
        </option>
      ))}
    </select>
  );
}

export function CategoryForm({
  categories,
  moneyIn,
  busy,
  onSay,
  onClose,
}: Sends & { categories: Category[]; moneyIn: boolean }) {
  const [code, setCode] = useState<Category["code"] | "">("");
  const [forPayer, setForPayer] = useState(false);
  return (
    <form
      aria-label="改科目"
      className="space-y-2"
      onSubmit={async (event) => {
        event.preventDefault();
        if (code && (await onSay({ aspect: "category", category: code, for_payer: forPayer }))) onClose();
      }}
    >
      <CategorySelect label="科目" categories={offered(categories, moneyIn)} value={code} onChange={setCode} />
      <label className="flex items-center gap-2 text-sm">
        <input type="checkbox" checked={forPayer} onChange={(event) => setForPayer(event.target.checked)} />
        这个收款方的每一笔都这样
      </label>
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !code} className="btn-primary py-1 text-sm">
          保存
        </button>
        <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
          取消
        </button>
      </div>
    </form>
  );
}

interface Share {
  category: Category["code"] | "";
  amount: string;
}

/** An amount as ten-thousandths, so that what a split leaves adds up exactly. */
const units = (amount: string) => Math.round(Number(amount) * 10_000);

export function SplitForm({
  categories,
  moneyIn,
  amount,
  busy,
  onSay,
  onClose,
}: Sends & { categories: Category[]; moneyIn: boolean; amount: string }) {
  const [shares, setShares] = useState<Share[]>([
    { category: "", amount: "" },
    { category: "", amount: "" },
  ]);
  // The only sum that a page makes: what is left while a split is typed. The server does the split.
  const left = units(amount) - shares.reduce((sum, of) => sum + (Number(of.amount) > 0 ? units(of.amount) : 0), 0);
  const ready = shares.every((of) => of.category && Number(of.amount) > 0);
  const change = (at: number, changes: Partial<Share>) =>
    setShares(shares.map((of, index) => (index === at ? { ...of, ...changes } : of)));
  return (
    <form
      aria-label="拆分"
      className="space-y-2"
      onSubmit={async (event) => {
        event.preventDefault();
        if (!ready) return;
        const said = shares.map((of) => ({ category: of.category as Category["code"], amount: of.amount }));
        if (await onSay({ aspect: "split", shares: said })) onClose();
      }}
    >
      {shares.map((share, at) => (
        <div key={at} className="flex gap-2">
          <CategorySelect
            label={`第 ${at + 1} 项科目`}
            categories={offered(categories, moneyIn)}
            value={share.category}
            onChange={(category) => change(at, { category })}
          />
          <input
            aria-label={`第 ${at + 1} 项金额`}
            className="input w-28 py-1 text-right text-sm tabular-nums"
            inputMode="decimal"
            placeholder="金额"
            value={share.amount}
            onChange={(event) => change(at, { amount: event.target.value.trim() })}
          />
        </div>
      ))}
      <button
        type="button"
        className="btn-secondary py-1 text-xs"
        onClick={() => setShares([...shares, { category: "", amount: "" }])}
      >
        ＋ 再加一项
      </button>
      {left !== 0 && (
        <p className="text-xs text-content-muted">
          {left > 0 ? `还剩 ${left / 10_000} 记为待确认` : `比这笔钱多了 ${-left / 10_000}`}
        </p>
      )}
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !ready} className="btn-primary py-1 text-sm">
          保存
        </button>
        <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
          取消
        </button>
      </div>
    </form>
  );
}

/** The amount or the day of a row that was read wrong. */
export function CorrectionForm({
  rowId,
  amount,
  day,
  busy,
  onSay,
  onClose,
}: Sends & { rowId: string; amount: string; day: string }) {
  const [newAmount, setAmount] = useState(amount);
  const [newDay, setDay] = useState(day);
  return (
    <form
      aria-label="改金额或日期"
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
          aria-label="金额"
          className="input w-32 py-1 text-right text-sm tabular-nums"
          inputMode="decimal"
          value={newAmount}
          onChange={(event) => setAmount(event.target.value.trim())}
        />
        <input
          aria-label="日期"
          type="date"
          className="input py-1 text-sm"
          value={newDay}
          onChange={(event) => setDay(event.target.value)}
        />
      </div>
      <div className="flex gap-2">
        <button type="submit" disabled={busy || !(Number(newAmount) > 0) || !newDay} className="btn-primary py-1 text-sm">
          保存
        </button>
        <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
          取消
        </button>
      </div>
    </form>
  );
}
