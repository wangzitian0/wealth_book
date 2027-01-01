"use client";

// Add, from any page: files, a record of money paid, got or moved, or a thing that a person has, in a panel over the
// page. Each lands on what it made: files on the upload page, a record on its transaction, an asset on its page.

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { AddAsset } from "@/components/assets/AddAsset";
import { RecordForm } from "@/components/record/RecordForm";
import { Sheet } from "@/components/Sheet";

const KINDS = ["upload", "record", "asset"] as const;

type Kind = Exclude<(typeof KINDS)[number], "upload">; // files have a page of their own

export function AddSheet({ initial, onClose }: { initial?: Kind; onClose: () => void }) {
  const app = useTranslations("app");
  const t = useTranslations("home.add");
  const router = useRouter();
  const [kind, setKind] = useState<Kind | undefined>(initial);
  function land(href: string) {
    onClose();
    router.push(href);
  }
  return (
    // Anew for each step, so that the keyboard stays inside it.
    <Sheet key={kind ?? "menu"} title={kind ? t(`${kind}.title`) : app("add")} onClose={onClose}>
      {kind === "record" ? (
        <>
          <RecordForm onRecorded={(id) => land(`/transactions/${id}?recorded=1`)} onLeave={onClose} />
          <button type="button" className="tap mt-3 text-sm text-accent hover:underline" onClick={() => land("/journal")}>
            {t("record.advanced")} ›
          </button>
        </>
      ) : kind === "asset" ? (
        <AddAsset onLeave={onClose} onAdded={land} />
      ) : (
        <ul className="card card-list divide-y">
          {KINDS.map((of) => (
            <li key={of}>
              <button
                type="button"
                aria-label={t(`${of}.title`)}
                className="flex w-full items-center justify-between gap-3 p-4 text-left hover:bg-surface-muted"
                onClick={() => (of === "upload" ? land("/upload") : setKind(of))}
              >
                <span>
                  <span className="block font-medium">{t(`${of}.title`)}</span>
                  <span className="block text-xs text-content-muted">{t(`${of}.about`)}</span>
                </span>
                <span aria-hidden="true" className="text-content-muted">
                  ›
                </span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </Sheet>
  );
}
