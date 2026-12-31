"use client";

// Add, from any page: files, a trade, the value of a thing or a record of money paid or got, in a panel at the side.
// The forms are those of the pages that list what they make.

import Link from "next/link";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { SendFiles } from "@/components/files/SendFiles";
import { TradeForm } from "@/components/portfolio/Trades";
import { RecordForm } from "@/components/record/RecordForm";
import { Sheet } from "@/components/Sheet";
import { ErrorAlert, Loading } from "@/components/ui";
import { ValueForm } from "@/components/values/ValueForm";
import { useAccounts, useSaveTrade, useSaveValuation, useSettings, useTrades, useValuations } from "@/lib/api/queries";
import { today } from "@/lib/period";

const KINDS = ["upload", "trade", "value", "record"] as const;

type Kind = (typeof KINDS)[number];

/** Under a form, once it is saved: where what it made can be seen. */
function Saved({ href, page, onClose }: { href: string; page: string; onClose: () => void }) {
  const t = useTranslations("home.add");
  return (
    <p role="status" className="mt-3 text-sm">
      {t.rich("saved", {
        page,
        link: (words) => (
          <Link href={href} className="text-accent underline" onClick={onClose}>
            {words}
          </Link>
        ),
      })}
    </p>
  );
}

function Trade({ onClose }: { onClose: () => void }) {
  const t = useTranslations("home.add");
  const nav = useTranslations("app.nav");
  const trades = useTrades(today());
  const accounts = useAccounts(); // those that can have paid for it
  const save = useSaveTrade();
  const error = trades.error ?? accounts.error ?? save.error;
  return (
    <>
      {error && <ErrorAlert message={error.message} />}
      {trades.data && accounts.data ? (
        <TradeForm
          held={trades.data.accounts}
          accounts={accounts.data}
          disabled={save.isPending}
          onSave={(trade, saved) => save.mutate(trade, { onSuccess: saved })}
        />
      ) : (
        !error && <Loading label={t("loadingAccounts")} />
      )}
      {save.isSuccess && <Saved href="/portfolio" page={nav("portfolio")} onClose={onClose} />}
    </>
  );
}

function Value({ onClose }: { onClose: () => void }) {
  const t = useTranslations("home.add");
  const nav = useTranslations("app.nav");
  const values = useValuations();
  const settings = useSettings();
  const save = useSaveValuation();
  const error = values.error ?? settings.error ?? save.error;
  return (
    <>
      {error && <ErrorAlert message={error.message} />}
      {values.data && settings.data ? (
        <ValueForm
          kinds={values.data.kinds}
          base={settings.data.base_currency}
          disabled={save.isPending}
          onSave={(typed, saved) => save.mutate(typed, { onSuccess: saved })}
        />
      ) : (
        !error && <Loading label={t("loadingKinds")} />
      )}
      {save.isSuccess && <Saved href="/assets" page={nav("assets")} onClose={onClose} />}
    </>
  );
}

function Note({ onClose }: { onClose: () => void }) {
  return <RecordForm onLeave={onClose} />;
}

const FORMS = { upload: SendFiles, trade: Trade, value: Value, record: Note };

export function AddSheet({ onClose }: { onClose: () => void }) {
  const app = useTranslations("app");
  const t = useTranslations("home.add");
  const [kind, setKind] = useState<Kind>();
  const Form = kind && FORMS[kind];
  return (
    // Anew for each step, so that the keyboard stays inside it.
    <Sheet key={kind ?? "menu"} title={kind ? t(`${kind}.title`) : app("add")} onClose={onClose}>
      {Form ? (
        <Form onClose={onClose} />
      ) : (
        <ul className="space-y-3">
          {KINDS.map((of) => (
            <li key={of}>
              <button
                type="button"
                aria-label={t(`${of}.title`)}
                className="card w-full p-4 text-left hover:bg-surface-muted"
                onClick={() => setKind(of)}
              >
                <span className="block font-medium">{t(`${of}.title`)}</span>
                <span className="block text-xs text-content-muted">{t(`${of}.about`)}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Sheet>
  );
}
