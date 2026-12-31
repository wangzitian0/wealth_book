// A panel at the side of the page. It keeps the keyboard inside it, closes on Escape, and the page behind it does not
// scroll meanwhile.

import { useTranslations } from "next-intl";
import { useEffect, useId, useRef } from "react";

const FOCUSABLE = 'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])';

interface Props {
  title: string;
  onClose: () => void;
  children: React.ReactNode;
}

export function Sheet({ title, onClose, children }: Props) {
  const t = useTranslations("app");
  const panel = useRef<HTMLDivElement>(null);
  const titleId = useId();

  useEffect(() => {
    const opener = document.activeElement as HTMLElement | null;
    const overflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    panel.current?.querySelector<HTMLElement>(FOCUSABLE)?.focus();
    return () => {
      document.body.style.overflow = overflow;
      opener?.focus(); // back to the figure that opened it
    };
  }, []);

  // Heard on the whole document: a button that is off while something is saved gives the keyboard to the page.
  useEffect(() => {
    function keys(event: KeyboardEvent) {
      if (event.key === "Escape") return onClose();
      if (event.key !== "Tab") return;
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
  }, [onClose]);

  return (
    <div className="fixed inset-0 z-50">
      <div className="absolute inset-0 bg-black/60" onClick={onClose} aria-hidden="true" />
      <div
        ref={panel}
        role="dialog"
        aria-modal="true"
        aria-labelledby={titleId}
        className="absolute inset-y-0 right-0 flex w-full max-w-lg flex-col bg-surface-card shadow-xl sm:border-l"
      >
        <div className="flex items-center justify-between gap-3 border-b px-4 py-3">
          <h2 id={titleId} className="min-w-0 break-words font-semibold">
            {title}
          </h2>
          <button type="button" onClick={onClose} className="btn-secondary shrink-0 py-1 text-sm">
            {t("close")}
          </button>
        </div>
        <div className="flex-1 overflow-y-auto overscroll-contain p-4">{children}</div>
      </div>
    </div>
  );
}
