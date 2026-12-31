"use client";

import { useTranslations } from "next-intl";
import { useRef, useState } from "react";

import { SaidFields, saidIn } from "@/components/files/SaidFields";
import type { Said } from "@/lib/api/client";
import type { Upload } from "@/lib/api/queries";
import { useSaid } from "@/lib/said";

interface Props {
  uploads: Upload[];
  onFiles: (files: File[], said: Said) => void;
  onResend: (upload: Upload) => void;
  onRemove: (key: number) => void;
}

export function FileUploader({ uploads, onFiles, onResend, onRemove }: Props) {
  const t = useTranslations("files.upload");
  const said = useSaid();
  const [dragging, setDragging] = useState(false);
  const camera = useRef<HTMLInputElement>(null);
  const hint = useRef<HTMLFormElement>(null);

  const send = (files: File[]) => onFiles(files, hint.current ? saidIn(hint.current) : {});

  function choose(event: React.ChangeEvent<HTMLInputElement>) {
    send(Array.from(event.target.files ?? []));
    event.target.value = ""; // so that the same file can be chosen again
  }

  return (
    <div id="upload" className="scroll-mt-4 space-y-3">
      <label
        onDragOver={(event) => {
          event.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(event) => {
          event.preventDefault();
          setDragging(false);
          send(Array.from(event.dataTransfer.files));
        }}
        className={`block cursor-pointer rounded-2xl border-2 border-dashed !border-accent bg-accent-muted p-6 text-center ${dragging ? "ring-2 ring-accent" : ""}`}
      >
        <input
          type="file"
          multiple
          accept=".pdf,.csv,.png,.jpg,.jpeg"
          onChange={choose}
          className="sr-only"
          aria-label={t("input")}
        />
        <span className="block font-bold text-accent">{t("drop")}</span>
        <span className="mt-1 block text-xs text-content-muted">{t("formats")}</span>
      </label>
      <input ref={camera} type="file" accept="image/*" capture="environment" onChange={choose} className="hidden" />
      <button type="button" onClick={() => camera.current?.click()} className="btn-secondary w-full text-sm md:hidden">
        {t("camera")}
      </button>

      <details className="text-sm">
        <summary className="cursor-pointer text-content-muted">{t("sayNext")}</summary>
        <form ref={hint} onSubmit={(event) => event.preventDefault()} className="card mt-2 p-3">
          <SaidFields of={t("nextFiles")} />
        </form>
      </details>

      {uploads.length > 0 && (
        <ul aria-label={t("sent")} className="card divide-y">
          {uploads.map((each) => (
            <li key={each.key} className="flex items-center gap-3 px-4 py-2 text-sm">
              <div className="min-w-0 flex-1">
                <p className="break-words font-medium">{each.file.name}</p>
                <p className={`text-xs ${each.state === "failed" ? "text-status-error" : "text-content-muted"}`}>
                  {each.reason
                    ? t("stateWithReason", { state: t(`state.${each.state}`), reason: said(each.reason) })
                    : t(`state.${each.state}`)}
                </p>
              </div>
              {each.state === "failed" && (
                <>
                  <button type="button" onClick={() => onResend(each)} className="btn-secondary py-1">
                    {t("sendAgain")}
                  </button>
                  <button type="button" onClick={() => onRemove(each.key)} className="btn-secondary py-1">
                    {t("remove")}
                  </button>
                </>
              )}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
