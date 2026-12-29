"use client";

import { NewAccountForm } from "@/components/accounts/AccountForm";
import { AccountList } from "@/components/accounts/AccountList";
import { ErrorAlert, Loading, PageHeader } from "@/components/ui";
import {
  type Account,
  useAccounts,
  useChangeAccount,
  useCreateAccount,
  useDeleteAccount,
  useOpeningBalance,
  useSettings,
} from "@/lib/api/queries";

export default function AccountsPage() {
  const accounts = useAccounts();
  const settings = useSettings();
  const creation = useCreateAccount();
  const change = useChangeAccount();
  const deletion = useDeleteAccount();
  const opening = useOpeningBalance();
  const failed = accounts.error ?? settings.error ?? change.error ?? deletion.error ?? opening.error;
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
          <NewAccountForm
            accounts={accounts.data}
            base={settings.data.base_currency}
            saving={creation.isPending}
            error={creation.error}
            onCreate={(account) => done(creation.mutateAsync(account))}
          />
          <AccountList
            accounts={accounts.data}
            saving={change.isPending || opening.isPending}
            onChange={(id, changes) => done(change.mutateAsync({ id, changes }))}
            onOpen={(id, day, amount) => done(opening.mutateAsync({ id, day, amount }))}
            onDelete={confirmDelete}
          />
        </>
      ) : (
        !failed && <Loading label="Loading accounts" />
      )}
    </div>
  );
}
