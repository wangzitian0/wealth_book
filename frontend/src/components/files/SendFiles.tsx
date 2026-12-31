"use client";

// Files sent from another page than Files: once all have arrived, that page says how each one goes.

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState } from "react";

import { useUploads } from "@/lib/api/queries";

import { FileUploader } from "./FileUploader";

export function SendFiles({ onClose }: { onClose: () => void }) {
  const t = useTranslations("home.add");
  const router = useRouter();
  const { uploads, add, resend, remove } = useUploads();
  const [kept, setKept] = useState(0); // files that were chosen and not taken back
  const sent = kept - uploads.length;

  const show = useCallback(() => {
    onClose();
    router.push("/files");
  }, [onClose, router]);
  // All arrived: the files say how each one goes. One that did not arrive stays here, with its reason.
  const arrived = kept > 0 && uploads.length === 0;
  useEffect(() => {
    if (arrived) show();
  }, [arrived, show]);
  return (
    <div className="space-y-3">
      <FileUploader
        uploads={uploads}
        onFiles={(files, said) => {
          setKept((all) => all + files.length);
          add(files, said);
        }}
        onResend={resend}
        onRemove={(key) => {
          setKept((all) => all - 1);
          remove(key);
        }}
      />
      {sent > 0 && uploads.length > 0 && uploads.every((each) => each.state === "failed") && (
        <button type="button" className="btn-secondary w-full text-sm" onClick={show}>
          {t("sent")}
        </button>
      )}
    </div>
  );
}
