// Open an account, wherever it is asked for: the form in a panel, which closes once the account is there.

import { useTranslations } from "next-intl";

import { NewAccountForm } from "@/components/accounts/AccountForm";
import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading } from "@/components/ui";
import { type NewAccount, useAccounts, useCreateAccount, useSettings } from "@/lib/api/queries";

interface Props {
  of: Pick<NewAccount, "type" | "kind">;
  /** With the account that was made, or with nothing when the panel was closed without one. */
  onClose: (made?: NewAccount) => void;
}

export function NewAccountSheet({ of, onClose }: Props) {
  const t = useTranslations("wealth.accountForm");
  const loading = useTranslations("wealth.accounts");
  const accounts = useAccounts();
  const settings = useSettings();
  const creation = useCreateAccount({ listed: false });
  const failed = accounts.error ?? settings.error;
  return (
    <Sheet title={t("newTitle")} onClose={() => onClose()}>
      {failed && <ErrorAlert message={failed.message} />}
      {accounts.data && settings.data ? (
        <NewAccountForm
          accounts={accounts.data}
          base={settings.data.base_currency}
          saving={creation.isPending}
          error={creation.error}
          of={of}
          onCreate={(account) =>
            creation.mutateAsync(account).then(
              () => {
                onClose(account);
                return true;
              },
              () => false,
            )
          }
        />
      ) : (
        !failed && <Loading label={loading("loading")} />
      )}
    </Sheet>
  );
}
