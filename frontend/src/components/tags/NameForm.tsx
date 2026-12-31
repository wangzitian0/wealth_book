"use client";

import { useTranslations } from "next-intl";
import { useState } from "react";

/** A field for the name of a label or of a category, with the buttons that keep and drop it. */
export function NameForm({ label, from = "", busy, onDone, onClose }: {
  label: string;
  from?: string;
  busy: boolean;
  onDone: (name: string) => void;
  onClose: () => void;
}) {
  const t = useTranslations("transactions");
  const [name, setName] = useState(from);
  return (
    <form
      className="flex gap-2 px-3 py-2"
      onSubmit={(event) => {
        event.preventDefault();
        onDone(name.trim());
      }}
    >
      <input
        className="input min-w-0 flex-1"
        aria-label={label}
        maxLength={40}
        required
        autoFocus
        value={name}
        onChange={(event) => setName(event.target.value)}
      />
      <button type="submit" disabled={busy || !name.trim()} className="btn-primary py-1 text-sm">
        {t("common.save")}
      </button>
      <button type="button" className="btn-secondary py-1 text-sm" onClick={onClose}>
        {t("common.cancel")}
      </button>
    </form>
  );
}
