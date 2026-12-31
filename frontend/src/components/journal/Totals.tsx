// 记总数: what a person remembers an account changed by over months that no statement says. What the entries in those
// months do not say of it is "未说明".

import { useState } from "react";

import { ErrorAlert } from "@/components/ui";
import { grouped, ungrouped } from "@/lib/amount";
import { type Account, useNotedTotals, useNoteTotal, useVoidTotal } from "@/lib/api/queries";
import { signed } from "@/lib/format";
import { chineseMonth } from "@/lib/words";

/** An account that can hold or owe money, as a total is noted of. */
const takesTotal = (of: Account) =>
  of.active && (of.type === "asset" || of.type === "liability") && !["in_transit", "outside", "investment", "fund"].includes(of.nature ?? "");

export function Totals({ accounts }: { accounts: Account[] }) {
  const totals = useNotedTotals();
  const noting = useNoteTotal();
  const voiding = useVoidTotal();
  const [account, setAccount] = useState("");
  const [first, setFirst] = useState("");
  const [last, setLast] = useState("");
  const [change, setChange] = useState("");
  const chosen = accounts.find((of) => of.id === account);
  const names = new Map(accounts.map((of) => [of.id, of.name]));
  const failed = totals.error ?? noting.error ?? voiding.error;

  async function save(event: React.FormEvent) {
    event.preventDefault();
    const total = { account_id: account, first_month: first, last_month: last || null, change: ungrouped(change) };
    await noting.mutateAsync(total).then(
      () => setChange(""),
      () => undefined,
    );
  }

  return (
    <section aria-label="记总数" className="card space-y-3 p-4">
      <h2 className="text-sm font-semibold">记总数</h2>
      <p className="text-xs text-content-muted">
        没有账单的月份，记得某个账户一共变了多少就记在这里，比如“现金 11 月到 12 月共少了
        10,000”。上面记过的几笔算在里面，剩下说不清的部分是“未说明”。
      </p>
      <form onSubmit={save} aria-label="记总数" className="flex flex-wrap items-end gap-2">
        <label className="flex min-w-0 flex-1 basis-full flex-col gap-1 text-xs text-content-muted sm:basis-0">
          账户
          <select required className="input py-1 text-sm" value={account} onChange={(e) => setAccount(e.target.value)}>
            <option value="" disabled>
              选一个账户
            </option>
            {accounts.filter(takesTotal).map((of) => (
              <option key={of.id} value={of.id}>
                {of.name} ({of.currency})
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs text-content-muted">
          从
          <input type="month" required className="input py-1 text-sm" value={first} onChange={(e) => setFirst(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-xs text-content-muted">
          到（只有一个月可不填）
          <input type="month" min={first} className="input py-1 text-sm" value={last} onChange={(e) => setLast(e.target.value)} />
        </label>
        <label className="flex flex-col gap-1 text-xs text-content-muted">
          {chosen?.type === "liability" ? "欠款变化（还掉了写负数）" : "变化（少了写负数）"}
          <input
            required
            inputMode="decimal"
            pattern={`-?${grouped(2)}`}
            className="input w-32 py-1 text-right text-sm"
            placeholder="-1000.00"
            value={change}
            onChange={(e) => setChange(e.target.value)}
          />
        </label>
        <button type="submit" disabled={noting.isPending} className="btn-primary py-1 text-sm">
          记下
        </button>
      </form>
      {failed && <ErrorAlert message={failed.message} />}
      {(totals.data ?? []).length > 0 && (
        <ul aria-label="记过的总数" className="divide-y border-t">
          {totals.data?.map((of) => (
            <li key={of.id} className="flex flex-wrap items-center justify-between gap-2 py-2 text-sm">
              <span className="min-w-0 break-words">
                {names.get(of.account_id)} · {chineseMonth(of.first_month)}
                {of.last_month !== of.first_month && `—${chineseMonth(of.last_month)}`}
                <span className="block text-xs text-content-muted">
                  {of.used ? `其中未说明 ${signed(of.unexplained, of.currency)}` : "账单已经说明了这几个月，不再用它"}
                </span>
              </span>
              <span className="flex items-center gap-3">
                <span className="tabular-nums">{signed(of.change, of.currency)}</span>
                <button
                  type="button"
                  disabled={voiding.isPending}
                  className="btn-secondary py-1 text-xs"
                  onClick={() => voiding.mutate(of.id)}
                >
                  删掉
                </button>
              </span>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
