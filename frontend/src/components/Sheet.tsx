// A panel over the page: at its foot on a narrow screen, in its middle on a wide one. It keeps the keyboard inside it,
// closes on Escape, and the page behind it does not scroll meanwhile. One that stands `beside` what opened it goes into
// the second column of a statement page: the page stays in use, and Escape closes it.

import { X } from "lucide-react";
import { useTranslations } from "next-intl";
import { useEffect, useId, useRef } from "react";

import { Beside } from "@/components/statements/Levels";

const FOCUSABLE = 'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])';

interface Props {
  title: string;
  onClose: () => void;
  beside?: boolean;
  children: React.ReactNode;
}

export function Sheet({ title, onClose, beside = false, children }: Props) {
  const t = useTranslations("app");
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();

  useEffect(() => {
    if (beside) return;
    const opener = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    panel.current?.querySelector<HTMLElement>(FOCUSABLE)?.focus();
    return () => {
      document.body.style.overflow = overflow;
      opener?.focus(); // back to the figure that opened it
    };
  }, [beside]);

  // Heard on the whole document: a button that is off while something is saved gives the keyboard to the page.
  useEffect(() => {
    function keys(event: KeyboardEvent) {
      // A panel over the page hears the keyboard before a column of it.
      if (beside && document.querySelector('[aria-modal="true"]')) return;
      if (event.key === "Escape") return onClose();
      if (beside || event.key !== "Tab") return;
      const all = panel.current?.querySelectorAll<HTMLElement>(FOCUSABLE);
      const first = all?.[0];
      const last = all?.[all.length - 1];
      if (!panel.current?.contains(document.activeElement)) {
        event.preventDefault();
        first?.focus();
      } else if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last?.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first?.focus();
      }
    }
    document.addEventListener("keydown", keys);
    return () => document.removeEventListener("keydown", keys);
  }, [onClose, beside]);

  const column = (
    <div
      ref={panel}
      role="dialog"
      aria-modal={beside ? undefined : true}
      aria-labelledby={titleId}
      className={
        beside
          ? "card flex max-h-[calc(100dvh-2rem)] flex-col"
          : "absolute inset-x-0 bottom-0 flex max-h-[88dvh] flex-col rounded-t-[20px] bg-surface shadow-xl md:relative md:inset-auto md:max-h-[86dvh] md:w-full md:max-w-lg md:rounded-[20px] md:border"
      }
    >
      <div className="flex items-center justify-between gap-3 border-b px-4 py-3">
        <h2 id={titleId} className="min-w-0 break-words font-semibold">
          {title}
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label={t("close")}
          className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-surface-muted text-content-muted"
        >
          <X aria-hidden="true" className="h-4 w-4" />
        </button>
      </div>
      <div className="flex-1 overflow-y-auto overscroll-contain p-4">{children}</div>
    </div>
  );
  if (beside) return <Beside>{column}</Beside>;
  return (
    // No margin: the column that it was opened from may space its children.
    <div className="fixed inset-0 z-50 !m-0 md:flex md:items-center md:justify-center md:p-6">
      <div className="absolute inset-0 bg-black/60" onClick={onClose} aria-hidden="true" />
      {column}
    </div>
  );
}
