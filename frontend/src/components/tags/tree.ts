// Labels are a tree whose tops are groups. The server lists a parent before its children.

import type { Tag } from "@/lib/api/queries";

export interface Placed {
  tag: Tag;
  depth: number; // of a label of a group: 0
}

/** The labels under a group, as they are read from top to bottom. */
export function placed(tags: Tag[], groupId: string): Placed[] {
  const depth = new Map<string, number>([[groupId, -1]]);
  const found: Placed[] = [];
  for (const tag of tags) {
    if (tag.group_id !== groupId || tag.parent_id === null) continue;
    const at = (depth.get(tag.parent_id) ?? -1) + 1;
    depth.set(tag.id, at);
    found.push({ tag, depth: at });
  }
  return found;
}
