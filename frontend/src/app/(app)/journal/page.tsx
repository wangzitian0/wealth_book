"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

import { EntryForm } from "@/components/journal/EntryForm";
import { EntryList } from "@/components/journal/EntryList";
import { Totals } from "@/components/journal/Totals";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  type JournalShown,
  useAccounts,
  useDeleteDraft,
  useJournal,
  usePostEntry,
  useRestoreEntry,
  useSettings,
  useTypeEntry,
  useVoidEntry,
} from "@/lib/api/queries";

const SHOWN = ["typed", "draft", "void"] as const;

const PAGE = 100;

export default function JournalPage() {
  const t = useTranslations("transactions");
  const [shown, setShown] = useState<JournalShown>("typed");
  const [limit, setLimit] = useState(PAGE);
  const accounts = useAccounts();
  const settings = useSettings();
  const entries = useJournal(shown, limit);
  const typing = useTypeEntry();
  const voiding = useVoidEntry();
  const posting = usePostEntry();
  const deleting = useDeleteDraft();
  const restoring = useRestoreEntry();
  const changing = [voiding, posting, deleting, restoring];
  const failed = entries.error ?? accounts.error ?? settings.error ?? changing.find((of) => of.error)?.error;

  return (
    <div className="space-y-4">
      <PageHeader title={t("journal.title")} description={t("journal.description")} />
      {accounts.data && settings.data && (
        <EntryForm
          accounts={accounts.data}
          base={settings.data.base_currency}
          saving={typing.isPending}
          error={typing.error}
          onType={(entry) =>
            typing.mutateAsync(entry).then(
              () => true,
              () => false,
            )
          }
        />
      )}
      {accounts.data && <Totals accounts={accounts.data} />}
      <div role="group" aria-label={t("journal.shownLabel")} className="flex flex-wrap gap-1">
        {SHOWN.map((key) => (
          <button
            key={key}
            type="button"
            aria-pressed={shown === key}
            className={`btn-secondary py-1 text-sm ${shown === key ? "border-accent font-medium text-accent" : ""}`}
            onClick={() => {
              setShown(key);
              setLimit(PAGE);
            }}
          >
            {t(`journal.shown.${key}`)}
          </button>
        ))}
      </div>
      {failed && <ErrorAlert message={failed.message} />}
      {entries.data && accounts.data ? (
        <>
          <EntryList
            entries={entries.data}
            accounts={accounts.data}
            busy={changing.some((of) => of.isPending)}
            onVoid={(id, reason) => voiding.mutate({ id, reason })}
            onPost={(id) => posting.mutate(id)}
            onDelete={(id) => deleting.mutate(id)}
            onRestore={(id) => restoring.mutate(id)}
          />
          {entries.data.length === limit && limit < 5000 && (
            <button type="button" className="btn-secondary text-sm" onClick={() => setLimit(limit + PAGE)}>
              {t("journal.more")}
            </button>
          )}
        </>
      ) : (
        !failed && <Loading label={t("journal.loading")} />
      )}
    </div>
  );
}
