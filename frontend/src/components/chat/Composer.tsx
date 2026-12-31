"use client";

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
      className="card flex items-end gap-2 p-2"
      onSubmit={(event) => {
        event.preventDefault();
        if (!disabled && !empty) onAsk();
      }}
    >
      <textarea
        aria-label={t("question")}
        className="input min-w-0 flex-1 resize-none text-base md:text-sm"
        rows={3}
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
      <button type="submit" className="btn-primary text-sm" disabled={disabled || empty}>
        {t("ask")}
      </button>
    </form>
  );
}
