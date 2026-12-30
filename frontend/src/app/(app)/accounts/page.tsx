"use client";

import { useState } from "react";

import { NewAccountForm } from "@/components/accounts/AccountForm";
import { AccountList } from "@/components/accounts/AccountList";
import { OpeningBalances } from "@/components/accounts/OpeningBalances";
import { UnknownKinds } from "@/components/accounts/UnknownKinds";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  type Account,
  useAccounts,
  useChangeAccount,
  useCreateAccount,
  useDeleteAccount,
  useOpeningBalances,
  useSettings,
  useSuggestKinds,
} from "@/lib/api/queries";

export default function AccountsPage() {
  const accounts = useAccounts();
  const settings = useSettings();
  const creation = useCreateAccount();
  const change = useChangeAccount();
  const deletion = useDeleteAccount();
  const opening = useOpeningBalances();
  const suggestion = useSuggestKinds();
  const [isOpening, setIsOpening] = useState(false);
  const failed = accounts.error ?? settings.error ?? change.error ?? deletion.error;
  const done = (action: Promise<unknown>) =>
    action.then(
      () => true,
      () => false,
    );

  function confirmDelete(account: Account) {
    if (window.confirm(`Delete ${account.name}? This works only while nothing is on it.`)) deletion.mutate(account.id);
  }

  return (
    <div className="space-y-4">
      <PageHeader
        title="Accounts"
        description="Your files and their rows make accounts. Add your own, name them and sort them under one another."
      />
      {failed && <ErrorAlert message={failed.message} />}
      {accounts.data && settings.data ? (
        <>
          <UnknownKinds
            accounts={accounts.data}
            ai={settings.data.ai_classification}
            asking={suggestion.isPending}
            answer={suggestion.data}
            error={suggestion.error}
            onAsk={() => suggestion.mutate()}
          />
          <NewAccountForm
            accounts={accounts.data}
            base={settings.data.base_currency}
            saving={creation.isPending}
            error={creation.error}
            onCreate={(account) => done(creation.mutateAsync(account))}
          />
          {isOpening ? (
            <OpeningBalances
              accounts={accounts.data}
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
              Set opening balances
            </button>
          )}
          <AccountList
            accounts={accounts.data}
            saving={change.isPending}
            onChange={(id, changes) => done(change.mutateAsync({ id, changes }))}
            onDelete={confirmDelete}
          />
        </>
      ) : (
        !failed && <Loading label="Loading accounts" />
      )}
    </div>
  );
}
