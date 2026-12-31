import { useEffect, useState } from "react";

/** The value once it has stood still for a moment: what is half typed is not asked about. */
export function useStill<Value>(value: Value): Value {
  const [still, setStill] = useState(value);
  const written = JSON.stringify(value);
  useEffect(() => {
    const later = setTimeout(() => setStill(written === undefined ? undefined : JSON.parse(written)), 300);
    return () => clearTimeout(later);
  }, [written]);
  return still;
}
