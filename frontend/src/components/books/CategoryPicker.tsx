// A category chosen out of the tree: a button that opens the same tree of things to tap that a transaction offers.

import { useTranslations } from "next-intl";
import { useState } from "react";

import { useCategoryPicks } from "@/components/books/NodeOptions";
import { PickTree } from "@/components/PickTree";
import { Sheet } from "@/components/Sheet";
import type { Category } from "@/lib/api/queries";

interface Props {
  /** Names the button, and unless `title` does, the sheet. */
  label: string;
  title?: string;
  /** What the button says. */
  text: string;
  className: string;
  categories: Category[];
  /** Spending that money coming back can lower: offered under a heading of its own. */
  givenBack?: Category[];
  /** The choice that stands, as `choiceValue` writes one. */
  value?: string;
  disabled?: boolean;
  /** What takes the person's own answer back, where there is one. */
  onTakeBack?: () => void;
  onPick: (choice: string) => void;
}

function Tree({ categories, value, onPick }: { categories: Category[]; value: string; onPick: (choice: string) => void }) {
  return <PickTree nodes={useCategoryPicks(categories)} value={value} onPick={onPick} />;
}

export function CategoryPicker({ label, title = label, text, className, categories, givenBack = [], value = "", disabled, onTakeBack, onPick }: Props) {
  const t = useTranslations("home.point");
  const [open, setOpen] = useState(false);
  function choose(choice: string) {
    setOpen(false);
    if (choice) onPick(choice); // a second tap on what stands changes nothing
  }
  return (
    <>
      <button type="button" aria-label={label} className={className} disabled={disabled} onClick={() => setOpen(true)}>
        {text}
      </button>
      {open && (
        <Sheet title={title} onClose={() => setOpen(false)}>
          <div className="space-y-3">
            <Tree categories={categories} value={value} onPick={choose} />
            {givenBack.length > 0 && (
              <section aria-label={t("givenBack")} className="space-y-1.5">
                <h3 className="text-xs font-bold text-content-muted">{t("givenBack")}</h3>
                <Tree categories={givenBack} value={value} onPick={choose} />
              </section>
            )}
            {onTakeBack && (
              <button
                type="button"
                className="btn-secondary w-full text-sm"
                onClick={() => {
                  setOpen(false);
                  onTakeBack();
                }}
              >
                {t("takeBack")}
              </button>
            )}
          </div>
        </Sheet>
      )}
    </>
  );
}
