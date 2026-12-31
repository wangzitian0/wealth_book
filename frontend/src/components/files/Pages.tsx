// The pages of an uploaded file as pictures, to be read beside what was read from it.

import { useTranslations } from "next-intl";

interface Props {
  fileId: string;
  shown: number;
  count: number;
}

/** A page is asked for when it is scrolled into sight: until then its place has the shape of a sheet. */
export function Pages({ fileId, shown, count }: Props) {
  const t = useTranslations("files.pages");
  return (
    <section
      aria-label={t("label")}
      tabIndex={0}
      className="card max-h-[60vh] space-y-3 overflow-y-auto p-3 xl:sticky xl:top-4 xl:max-h-[calc(100dvh-2rem)]"
    >
      {Array.from({ length: shown }, (_, index) => (
        // The image service of Next has no session to fetch a page with.
        // eslint-disable-next-line @next/next/no-img-element
        <img
          key={index}
          src={`/api/files/${fileId}/pages/${index + 1}`}
          alt={t("page", { page: index + 1 })}
          loading="lazy"
          className="aspect-[auto_210/297] w-full rounded border"
        />
      ))}
      {count > shown && (
        <p className="text-xs text-content-muted">
          {t("more", { shown, count })}
        </p>
      )}
    </section>
  );
}
