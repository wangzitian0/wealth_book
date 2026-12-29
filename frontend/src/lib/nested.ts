/** The items in their order, each followed by those that are part of it, with how deep each one stands. */
export function nested<Item>(
  items: Item[],
  id: (item: Item) => string,
  parent: (item: Item) => string | null | undefined,
): [Item, number][] {
  const there = new Set(items.map(id));
  const parts = new Map<string | null, Item[]>();
  for (const item of items) {
    const above = parent(item);
    const key = above && there.has(above) ? above : null;
    parts.set(key, [...(parts.get(key) ?? []), item]);
  }
  const under = (key: string | null, depth: number): [Item, number][] => {
    const found = parts.get(key) ?? [];
    parts.delete(key); // two lines of one account share what is part of it
    return found.flatMap((item) => [[item, depth] as [Item, number], ...under(id(item), depth + 1)]);
  };
  return under(null, 0);
}
