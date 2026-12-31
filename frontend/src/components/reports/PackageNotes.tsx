import { useTranslations } from "next-intl";

import type { Package } from "@/lib/api/queries";

export function PackageNotes({ notes }: { notes: NonNullable<Package["document"]["notes"]> }) {
  const t = useTranslations("statements.report");
  return (
    <section aria-label={t("notes")} className="card space-y-3 p-4 text-sm">
      <p className="text-content-muted">{notes.non_compliance_statement}</p>
      <dl className="space-y-2">
        {notes.items.map((note) => (
          <div key={note.note_id}>
            <dt className="font-medium">{note.label}</dt>
            <dd className="break-words text-content-muted">{note.disclosure}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
