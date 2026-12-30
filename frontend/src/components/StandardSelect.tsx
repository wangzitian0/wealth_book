import { STANDARDS, standardOf, type Standard } from "@/lib/standards";

export function StandardSelect({ value, onChange }: { value: Standard; onChange: (to: Standard) => void }) {
  return (
    <label className="flex items-center gap-2 text-sm">
      Standard
      <select value={value} onChange={(event) => onChange(standardOf(event.target.value))} className="input w-auto py-1">
        {STANDARDS.map(([id, name]) => (
          <option key={id} value={id}>
            {name}
          </option>
        ))}
      </select>
    </label>
  );
}
