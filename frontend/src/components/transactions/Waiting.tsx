// A note or a receipt that no line of a statement stands for: why it is counted nowhere, the line that it may be, and
// the person's answer.

import { type ChangeSaid, type Transaction, useToConfirm, useVoidEntry } from "@/lib/api/queries";
import { money, signed } from "@/lib/format";
import { chineseDay, WAITING_NAMES } from "@/lib/words";

interface Props {
  of: Transaction;
  busy: boolean;
  onSay: (said: ChangeSaid) => Promise<boolean>;
}

export function Waiting({ of, busy, onSay }: Props) {
  const point = useToConfirm().data?.find((each) => each.transaction_id === of.id);
  const drop = useVoidEntry();
  const [line] = point?.movements ?? [];
  const noted = of.how === "typed"; // else a receipt
  const answers: [string, ChangeSaid][] = noted
    ? line
      ? [
          ["就是这笔", { aspect: "pair", row_id: line.row_id, same: true }],
          ["不是这笔", { aspect: "pair", row_id: line.row_id, same: false }],
        ]
      : []
    : [
        ["废弃这张收据", { aspect: "void", restore: false }],
        ...(of.waiting === "alike" ? [["是另一笔，记上", { aspect: "alone" }] as [string, ChangeSaid]] : []),
      ];
  return (
    <section aria-label="等你回答" className="card space-y-2 p-3 text-sm">
      {of.noted && (
        <p className="text-lg tabular-nums text-content-muted">记的是 {signed(of.noted.amount, of.noted.currency)}</p>
      )}
      <p className="alert-warning">{WAITING_NAMES[of.waiting]}</p>
      {line && point && (
        <p className="break-words">
          账单里：{chineseDay(line.day)} {line.text} {money(line.amount, point.currency!)}
        </p>
      )}
      <div className="flex flex-wrap gap-2">
        {answers.map(([label, said], at) => (
          <button
            key={label}
            type="button"
            disabled={busy}
            className={at === 0 ? "btn-primary py-1" : "btn-secondary py-1"}
            onClick={() => void onSay(said)}
          >
            {label}
          </button>
        ))}
        {noted && (
          <button
            type="button"
            disabled={busy || drop.isPending}
            className="btn-secondary py-1"
            onClick={() => drop.mutate({ id: of.id, reason: "不需要这条记录" })}
          >
            删掉这条记录
          </button>
        )}
      </div>
      {drop.error && <p role="alert">{drop.error.message}</p>}
    </section>
  );
}
