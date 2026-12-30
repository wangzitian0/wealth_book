"use client";

import { useRef, useState } from "react";

import { SaidFields, saidIn } from "@/components/files/SaidFields";
import type { Said } from "@/lib/api/client";
import type { Upload } from "@/lib/api/queries";

interface Props {
  uploads: Upload[];
  onFiles: (files: File[], said: Said) => void;
  onResend: (upload: Upload) => void;
  onRemove: (key: number) => void;
}

const STATES = { waiting: "Waiting to be sent", sending: "Sending…", failed: "Not sent" };

export function FileUploader({ uploads, onFiles, onResend, onRemove }: Props) {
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
        className={`card block cursor-pointer border-dashed p-6 text-center ${dragging ? "border-accent bg-accent-muted" : ""}`}
      >
        <input
          type="file"
          multiple
          accept=".pdf,.csv,.png,.jpg,.jpeg"
          onChange={choose}
          className="sr-only"
          aria-label="Statement files"
        />
        <span className="block font-medium">Drop statement files here, or click to choose</span>
        <span className="mt-1 block text-xs text-content-muted">PDF, CSV, PNG or JPEG, up to 10 MB each</span>
      </label>
      <input ref={camera} type="file" accept="image/*" capture="environment" onChange={choose} className="hidden" />
      <button type="button" onClick={() => camera.current?.click()} className="btn-secondary w-full text-sm md:hidden">
        Take a picture
      </button>

      <details className="text-sm">
        <summary className="cursor-pointer text-content-muted">Say what the next files are</summary>
        <form ref={hint} onSubmit={(event) => event.preventDefault()} className="card mt-2 p-3">
          <SaidFields of="the next files" />
        </form>
      </details>

      {uploads.length > 0 && (
        <ul aria-label="Files being sent" className="card divide-y">
          {uploads.map((each) => (
            <li key={each.key} className="flex items-center gap-3 px-4 py-2 text-sm">
              <div className="min-w-0 flex-1">
                <p className="break-words font-medium">{each.file.name}</p>
                <p className={`text-xs ${each.state === "failed" ? "text-status-error" : "text-content-muted"}`}>
                  {STATES[each.state]}
                  {each.reason && `: ${each.reason}`}
                </p>
              </div>
              {each.state === "failed" && (
                <>
                  <button type="button" onClick={() => onResend(each)} className="btn-secondary py-1">
                    Send again
                  </button>
                  <button type="button" onClick={() => onRemove(each.key)} className="btn-secondary py-1">
                    Remove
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
