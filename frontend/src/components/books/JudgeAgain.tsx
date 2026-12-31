import type { Judging } from "@/lib/api/queries";

/** A payer is judged once. A person can have the model judge all that they did not name themselves once more. */
export function JudgeAgain({
  judging,
  asked,
  asking,
  onAsk,
}: {
  judging: Judging;
  asked: boolean; // on this page, so that the outcome is told to who asked for it
  asking: boolean;
  onAsk: () => void;
}) {
  return (
    <div className="card flex flex-wrap items-center gap-3 p-4">
      <button type="button" className="btn-secondary" disabled={asking || judging.running} onClick={onAsk}>
        重新判断付款方
      </button>
      {/* Under the button where there is no room for a readable line beside it. */}
      <p role="status" className="min-w-0 grow basis-60 text-sm text-content-muted">
        {judging.running
          ? "模型正在判断付款方，要几分钟。"
          : asked && judging.judged === 0
            ? "模型没有给出回答，什么都没变。"
            : asked && judging.judged !== null
              ? `重新判断了 ${judging.judged} 个付款方。`
              : "让模型再判断一遍每个付款方是什么。你定过的不变。"}
      </p>
    </div>
  );
}
