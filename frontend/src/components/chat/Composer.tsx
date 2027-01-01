"use client";

import { SendHorizontal } from "lucide-react";
import { useTranslations } from "next-intl";

interface Props {
  value: string;
  onChange: (value: string) => void;
  onAsk: () => void;
  disabled: boolean;
}

/** Where a question is written. Enter asks; with Shift it starts a new line. */
export function Composer({ value, onChange, onAsk, disabled }: Props) {
  const t = useTranslations("wealth.chat");
  const empty = !value.trim();
  return (
    <form
      className="flex items-end gap-2 rounded-[26px] border bg-surface-card py-1.5 pl-2 pr-1.5 shadow-sm"
      onSubmit={(event) => {
        event.preventDefault();
        if (!disabled && !empty) onAsk();
      }}
    >
      <textarea
        aria-label={t("question")}
        className="min-h-10 min-w-0 flex-1 resize-none bg-transparent px-2.5 py-2 text-base outline-none [field-sizing:content] max-h-32 md:text-sm"
        rows={1}
        maxLength={4000}
        placeholder={t("placeholder")}
        value={value}
        onChange={(event) => onChange(event.target.value)}
        onKeyDown={(event) => {
          // While an input method composes a character, Enter is its own.
          if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return;
          event.preventDefault();
          event.currentTarget.form!.requestSubmit();
        }}
      />
      <button
        type="submit"
        aria-label={t("ask")}
        className="flex h-10 w-10 shrink-0 items-center justify-center rounded-full bg-accent text-content-inverse hover:bg-accent-hover disabled:opacity-50"
        disabled={disabled || empty}
      >
        <SendHorizontal className="h-5 w-5" aria-hidden="true" />
      </button>
    </form>
  );
}
