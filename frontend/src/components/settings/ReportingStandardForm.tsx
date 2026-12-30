import { standardOf, type Standard } from "@/lib/standards";

import { StandardSelect } from "../StandardSelect";

interface Props {
  /** As stored; none: nobody chose one. */
  current: string | null;
  saving: boolean;
  onSave: (standard: Standard) => void;
}

/** The standard that the reports follow. A choice is saved at once. */
export function ReportingStandardForm({ current, saving, onSave }: Props) {
  return (
    <section aria-label="Reporting standard" className="card space-y-2 p-4 text-sm">
      <h2 className="font-medium">Reporting standard</h2>
      <StandardSelect value={standardOf(current)} onChange={onSave} />
      <p className="text-content-muted">
        It says which activity of the cash flow a movement is of: under the HK-like standard interest earned is investing
        and interest paid is financing.
      </p>
      {saving && <p role="status">Saving…</p>}
    </section>
  );
}
