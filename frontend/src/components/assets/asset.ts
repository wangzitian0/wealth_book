// What is one asset: a security is told by its symbol, else by its name; a typed thing by its kind and name.

export const securityOf = (of: { symbol: string | null; name: string | null }) => of.symbol ?? of.name ?? "";

export const securityPage = (symbol: string) => `/assets/item?${new URLSearchParams({ symbol })}`;

export const thingPage = (of: { kind: string; name: string }) =>
  `/assets/item?${new URLSearchParams({ kind: of.kind, name: of.name })}`;
