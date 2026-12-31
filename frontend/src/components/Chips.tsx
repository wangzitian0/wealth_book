// One choice of a few, each a button: the chosen one is pressed.

import { useId } from "react";

interface Props<Value extends string> {
  label: string;
  /** The label is heard and not shown: what stands around the choice says it already. */
  unlabelled?: boolean;
  options: (readonly [Value, string])[];
  value: Value;
  disabled?: boolean;
  onChange: (value: Value) => void;
}

export function Chips<Value extends string>({ label, unlabelled, options, value, disabled, onChange }: Props<Value>) {
  const id = useId();
  return (
    <div role="group" aria-labelledby={id} className="min-w-0 space-y-1">
      <p id={id} className={unlabelled ? "sr-only" : "text-xs text-content-muted"}>
        {label}
      </p>
      <div className="flex flex-wrap gap-2">
        {options.map(([of, name]) => (
          <button
            key={of}
            type="button"
            disabled={disabled}
            aria-pressed={of === value}
            onClick={() => onChange(of)}
            className="rounded-full border px-4 py-1.5 text-sm hover:bg-surface-muted disabled:opacity-50 aria-pressed:border-accent aria-pressed:bg-accent-muted aria-pressed:text-accent"
          >
            {name}
          </button>
        ))}
      </div>
    </div>
  );
}
