"use client";

import { useSearchParams } from "next/navigation";
import { useTranslations } from "next-intl";
import { Suspense, useState } from "react";

import { AccountList } from "@/components/accounts/AccountList";
import { NewAccountSheet } from "@/components/accounts/NewAccountSheet";
import { OpeningBalances } from "@/components/accounts/OpeningBalances";
import { UnknownKinds } from "@/components/accounts/UnknownKinds";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  type Account,
  useAccounts,
  useChangeAccount,
  useDeleteAccount,
  useMergeAccount,
  useOpeningBalances,
  useSettings,
  useSuggestKinds,
  useUnmergeAccount,
} from "@/lib/api/queries";

function Accounts() {
  const t = useTranslations("wealth.accounts");
  const open = useSearchParams().get("account") ?? undefined;
  const accounts = useAccounts();
  const settings = useSettings();
  const change = useChangeAccount();
  const deletion = useDeleteAccount();
  const merge = useMergeAccount();
  const unmerge = useUnmergeAccount();
  const opening = useOpeningBalances();
  const suggestion = useSuggestKinds();
  // A link that asks for the opening balances names the accounts that it asks about.
  const asked = useSearchParams().get("opening");
  const [isOpening, setIsOpening] = useState(asked !== null);
  // The side that an account is being opened on.
  const [adding, setAdding] = useState<Account["type"]>();
  const failed = accounts.error ?? settings.error ?? change.error ?? deletion.error ?? merge.error ?? unmerge.error;
  const done = (action: Promise<unknown>) =>
    action.then(
      () => true,
      () => false,
    );

  function confirmDelete(account: Account) {
    if (window.confirm(t("confirmDelete", { name: account.name }))) deletion.mutate(account.id);
  }

  return (
    <div className="space-y-4">
      <PageHeader title={t("title")} description={t("description")} />
      {failed && <ErrorAlert message={failed.message} />}
      {accounts.data && settings.data ? (
        <>
          <UnknownKinds
            accounts={accounts.data}
            ai={settings.data.ai_classification}
            // Nothing is asked twice of accounts that are not yet read as they are now.
            asking={suggestion.isPending || (suggestion.isSuccess && accounts.isFetching)}
            answer={suggestion.data}
            error={suggestion.error}
            onAsk={() => suggestion.mutate()}
          />
          <AccountList
            open={open}
            accounts={accounts.data}
            saving={change.isPending || merge.isPending || unmerge.isPending}
            reading={accounts.isFetching}
            onChange={(id, changes) => done(change.mutateAsync({ id, changes }))}
            onDelete={confirmDelete}
            onMerge={(id, into) => done(merge.mutateAsync({ id, into }))}
            onUnmerge={(id) => unmerge.mutate(id)}
            onAdd={setAdding}
          />
          {isOpening ? (
            <OpeningBalances
              accounts={accounts.data}
              first={asked?.split(",")}
              saving={opening.isPending}
              error={opening.error}
              onRecord={(balances) => done(opening.mutateAsync(balances))}
              onClose={() => {
                opening.reset();
                setIsOpening(false);
              }}
            />
          ) : (
            <button type="button" className="btn-secondary py-1 text-sm" onClick={() => setIsOpening(true)}>
              {t("setOpening")}
            </button>
          )}
          {adding && <NewAccountSheet of={{ type: adding }} onClose={() => setAdding(undefined)} />}
        </>
      ) : (
        !failed && <Loading label={t("loading")} />
      )}
    </div>
  );
}

export default function AccountsPage() {
  return (
    <Suspense>
      <Accounts />
    </Suspense>
  );
}
