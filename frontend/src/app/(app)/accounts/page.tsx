"use client";

import { useTranslations } from "next-intl";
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
  useMergeAccount,
  useOpeningBalances,
  useSettings,
  useSuggestKinds,
  useUnmergeAccount,
} from "@/lib/api/queries";

export default function AccountsPage() {
  const t = useTranslations("wealth.accounts");
  const accounts = useAccounts();
  const settings = useSettings();
  const creation = useCreateAccount();
  const change = useChangeAccount();
  const deletion = useDeleteAccount();
  const merge = useMergeAccount();
  const unmerge = useUnmergeAccount();
  const opening = useOpeningBalances();
  const suggestion = useSuggestKinds();
  const [isOpening, setIsOpening] = useState(false);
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
              {t("setOpening")}
            </button>
          )}
          <AccountList
            accounts={accounts.data}
            saving={change.isPending || merge.isPending || unmerge.isPending}
            onChange={(id, changes) => done(change.mutateAsync({ id, changes }))}
            onDelete={confirmDelete}
            onMerge={(id, into) => done(merge.mutateAsync({ id, into }))}
            onUnmerge={(id) => unmerge.mutate(id)}
          />
        </>
      ) : (
        !failed && <Loading label={t("loading")} />
      )}
    </div>
  );
}
