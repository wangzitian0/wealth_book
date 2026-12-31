import { useTranslations } from "next-intl";

import { Sheet } from "@/components/Sheet";
import type { Account } from "@/lib/api/queries";
import { money } from "@/lib/format";

/** Which account this one is the same as. */
export function MergeSheet({
  account,
  targets,
  saving,
  onMerge,
  onClose,
}: {
  account: Account;
  targets: Account[];
  saving: boolean;
  onMerge: (into: string) => Promise<boolean>;
  onClose: () => void;
}) {
  const t = useTranslations("wealth.accountMerge");
  return (
    <Sheet title={t("title", { name: account.name })} onClose={onClose}>
      <div className="space-y-3 text-sm">
        <p className="text-content-muted">{t("explain")}</p>
        <ul className="card divide-y">
          {targets.map((of) => (
            <li key={of.id}>
              <button
                type="button"
                disabled={saving}
                className="flex w-full items-baseline justify-between gap-3 px-3 py-2.5 text-left hover:bg-surface-muted"
                // A refusal is said on the page, under this panel: it closes either way.
                onClick={() => void onMerge(of.id).then(onClose)}
              >
                <span className="min-w-0 break-words font-medium">{of.name}</span>
                <span className="shrink-0 tabular-nums">
                  {of.balances.length === 0
                    ? money("0", of.currency)
                    : of.balances.map((each) => money(each.amount, each.currency)).join(", ")}
                </span>
              </button>
            </li>
          ))}
        </ul>
      </div>
    </Sheet>
  );
}
