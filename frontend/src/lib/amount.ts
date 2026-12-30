// A number as a person types it: the thousands may be grouped with commas, and only so. The server takes none.

/** For the `pattern` of a box, with so many places after the point; 0: a whole number. */
export const grouped = (places: number) =>
  `(\\d+|\\d{1,3}(,\\d{3})+)` + (places ? `(\\.\\d{1,${places}})?` : "");

export const ungrouped = (typed: string) => typed.replaceAll(",", "");
