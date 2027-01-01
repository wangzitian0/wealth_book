// Adding an asset, wherever it is asked for: the form, and what became of what it saved.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { securityPage, thingPage } from "@/components/assets/asset";
import { AssetForm } from "@/components/assets/AssetForm";
import { ErrorAlert, Loading } from "@/components/ui";
import { useAddAsset, useFileTargets, useSaveValuation, useSettings, useValuations } from "@/lib/api/queries";

interface Props {
  onLeave: () => void;
  /** Lands on what was added: else it says so below the form. */
  onAdded?: (href: string) => void;
}

export function AddAsset({ onLeave, onAdded }: Props) {
  const t = useTranslations("wealth.asset");
  const accounts = useFileTargets(); // those that can have paid for it
  const settings = useSettings();
  const values = useValuations();
  const add = useAddAsset();
  const value = useSaveValuation();
  // What was saved last: where it is now.
  const [saved, setSaved] = useState<{ href: string; said: "added" | "waits" }>();
  const error = accounts.error ?? settings.error ?? values.error ?? add.error ?? value.error;

  if (!accounts.data || !settings.data || !values.data)
    return error ? <ErrorAlert message={error.message} /> : <Loading label={t("loading")} />;
  return (
    <div className="space-y-3">
      {error && <ErrorAlert message={error.message} />}
      <AssetForm
        base={settings.data.base_currency}
        accounts={accounts.data}
        typed={values.data.kinds}
        disabled={add.isPending || value.isPending}
        onSave={(asset, done) =>
          add.mutate(asset, {
            onSuccess: (made) => {
              done();
              const href = made.account_id ? thingPage(asset) : securityPage(asset.name.toUpperCase());
              if (made.waits) setSaved({ href: "/todo", said: "waits" });
              else if (onAdded) onAdded(href);
              else setSaved({ href, said: "added" });
            },
          })
        }
        onValue={(typed, done) =>
          value.mutate(typed, {
            onSuccess: () => {
              done();
              if (onAdded) onAdded(thingPage(typed));
              else setSaved({ href: thingPage(typed), said: "added" });
            },
          })
        }
      />
      {saved && (
        <p role="status" className="text-sm">
          {t.rich(saved.said, {
            link: (words) => (
              <Link href={saved.href} className="text-accent underline" onClick={onLeave}>
                {words}
              </Link>
            ),
          })}
        </p>
      )}
    </div>
  );
}
