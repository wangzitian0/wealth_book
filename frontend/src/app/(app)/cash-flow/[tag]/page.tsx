"use client";

import { useParams } from "next/navigation";

import { TagView } from "@/components/drill/TagView";

export default function TagPage() {
  return <TagView id={useParams<{ tag: string }>().tag} />;
}
