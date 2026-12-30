import { useInstall } from "@/lib/install";

/** The offer to install the app, or on an iPhone how to do it. Nothing where there is neither. */
export function InstallPrompt() {
  const { kind, install, dismiss } = useInstall();
  if (!kind) return null;
  const offered = kind === "offer";
  return (
    <section aria-label="Install app" className="card mb-4 flex flex-wrap items-center gap-3 p-4 text-sm">
      <div className="min-w-48 flex-1">
        <p className="font-semibold">{offered ? "Install wealth_book" : "Add wealth_book to the home screen"}</p>
        <p className="text-content-muted">
          {offered
            ? "Open it from the home screen, in a window of its own."
            : "Open Share, then choose Add to Home Screen."}
        </p>
      </div>
      {offered && (
        <button type="button" className="btn-primary text-sm" onClick={() => void install()}>
          Install
        </button>
      )}
      <button type="button" className="btn-secondary text-sm" onClick={dismiss}>
        Not now
      </button>
    </section>
  );
}
