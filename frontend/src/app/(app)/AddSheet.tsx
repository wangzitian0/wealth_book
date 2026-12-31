"use client";

// Add, from any page: files, a record of money paid or got, or a thing that a person has, in a panel over the page. The
// forms are those of the pages that list what they make.

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { AddAsset } from "@/components/assets/AddAsset";
import { RecordForm } from "@/components/record/RecordForm";
import { Sheet } from "@/components/Sheet";

const KINDS = ["upload", "record", "asset"] as const;

type Kind = (typeof KINDS)[number];

function Note({ onClose }: { onClose: () => void }) {
  return <RecordForm onLeave={onClose} />;
}

function Asset({ onClose }: { onClose: () => void }) {
  return <AddAsset onLeave={onClose} />;
}

const FORMS = { record: Note, asset: Asset };

export function AddSheet({ onClose }: { onClose: () => void }) {
  const app = useTranslations("app");
  const t = useTranslations("home.add");
  const router = useRouter();
  // Files have a page of their own; the other two are filled in here.
  const [kind, setKind] = useState<Exclude<Kind, "upload">>();
  const Form = kind && FORMS[kind];
  return (
    // Anew for each step, so that the keyboard stays inside it.
    <Sheet key={kind ?? "menu"} title={kind ? t(`${kind}.title`) : app("add")} onClose={onClose}>
      {Form ? (
        <Form onClose={onClose} />
      ) : (
        <ul className="card divide-y">
          {KINDS.map((of) => (
            <li key={of}>
              <button
                type="button"
                aria-label={t(`${of}.title`)}
                className="flex w-full items-center justify-between gap-3 p-4 text-left hover:bg-surface-muted"
                onClick={() => {
                  if (of !== "upload") return setKind(of);
                  onClose();
                  router.push("/upload");
                }}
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
