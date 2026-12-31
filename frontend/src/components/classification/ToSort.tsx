// The payees that a person has said nothing of. What nobody could sort waits for them; what the model sorted is booked
// and stands apart, offered to confirm. Each is the most money first. One tap takes the suggestion for the payee;
// another category is chosen beside it.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { choiceOf } from "@/components/books/NodeOptions";
import { CategorySelect, offered } from "@/components/transactions/ChangeForms";
import { ErrorAlert, Loading } from "@/components/ui";
import { type Category, type Point, useCategories, usePayers, useSay, type Word } from "@/lib/api/queries";
import { money } from "@/lib/format";
import { useNames } from "@/lib/names";

interface Said {
  category: Word["category"];
  account: string | null;
}

function Payee({ point, categories, busy, onSay }: {
  point: Point;
  categories: Category[];
  busy: boolean;
  onSay: (said: Said) => void;
}) {
  const t = useTranslations("transactions.classification");
  const { category } = useNames();
  const [changing, setChanging] = useState(false);
  const suggested = point.category !== "TO_CONFIRM";
  const name = point.account ?? category(point.category!);
  return (
    <li className="space-y-1.5 py-2 text-sm">
      <div className="flex items-baseline justify-between gap-3">
        <b className="min-w-0 break-words">{point.name}</b>
        <span className="shrink-0 text-xs tabular-nums text-content-muted">
          {t("payments", { way: point.money_in ? "in" : "out", count: point.movements.length })} · {money(point.amount!, point.currency!)}
        </span>
      </div>
      <div className="flex flex-wrap gap-2">
        {suggested && (
          <button
            type="button"
            disabled={busy}
            className="chip flex-1 border-accent font-semibold text-accent"
            aria-label={t("acceptFor", { category: name, name: point.name })}
            onClick={() => onSay({ category: point.category as Word["category"], account: point.account })}
          >
            {t("accept", { category: name })}
          </button>
        )}
        {!changing && (
          <button
            type="button"
            className={`chip ${suggested ? "" : "flex-1"}`}
            aria-label={t(suggested ? "changeFor" : "chooseFor", { name: point.name })}
            onClick={() => setChanging(true)}
          >
            {t(suggested ? "change" : "choose")}
          </button>
        )}
      </div>
      {changing && (
        <div className="flex">
          <CategorySelect
            label={t("categoryOf", { name: point.name })}
            categories={offered(categories, Boolean(point.money_in))}
            value=""
            onChange={(choice) => onSay(choiceOf(choice))}
          />
        </div>
      )}
    </li>
  );
}

export const unsaidOf = (points: Point[]) =>
  points.filter(
    (point) => point.row_id && !point.transfer && !point.by_person && point.movements.some((of) => !of.by_person),
  );

export function ToSort() {
  const t = useTranslations("transactions.classification");
  const words = useTranslations("transactions.common");
  const payers = usePayers();
  const categories = useCategories();
  const say = useSay();
  const failed = payers.error ?? categories.error ?? say.error;
  // Those that nobody has said a word on: of a payee, of a transfer between own accounts there is nothing to say.
  const unsaid = unsaidOf(payers.data ?? []);
  const waiting = unsaid.filter((point) => point.category === "TO_CONFIRM");
  const guessed = unsaid.filter((point) => point.category !== "TO_CONFIRM");
  const list = (points: Point[], choices: Category[]) => (
    <ul className="divide-y">
      {points.map((point) => (
        <Payee
          key={[point.name, point.money_in, point.currency, point.category, point.account, point.row_id].join(" ")}
          point={point}
          categories={choices}
          busy={say.isPending}
          onSay={(said) => say.mutate([{ row_id: point.row_id!, for_payer: true, ...said }])}
        />
      ))}
    </ul>
  );
  return (
    <section aria-label={t("toSort")} className="card divide-y px-3.5">
      <div className="flex items-baseline justify-between gap-3 py-2 text-xs font-semibold text-content-muted">
        <h2>
          {t("toSort")}{" "}
          {waiting.length > 0 && <span className="font-normal">{t("payees", { count: waiting.length })}</span>}
        </h2>
        {unsaid.length > 0 && <span className="font-normal">{t("blue")}</span>}
      </div>
      {failed && <ErrorAlert message={failed.message} />}
      {!payers.data || !categories.data ? (
        !failed && <Loading label={words("loading")} />
      ) : (
        <>
          {waiting.length === 0 ? (
            <p className="py-3 text-sm text-content-muted">{t("sorted")}</p>
          ) : (
            list(waiting, categories.data)
          )}
          {guessed.length > 0 && (
            <>
              <div className="py-2">
                <h3 className="text-xs font-semibold text-content-muted">
                  {t("byModel")} <span className="font-normal">{t("payees", { count: guessed.length })}</span>
                </h3>
                <p className="text-xs text-content-muted">{t("byModelHelp")}</p>
              </div>
              {list(guessed, categories.data)}
            </>
          )}
        </>
      )}
    </section>
  );
}
