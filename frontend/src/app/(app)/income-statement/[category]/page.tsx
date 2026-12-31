"use client";

import { useParams } from "next/navigation";

import { CategoryView } from "@/components/drill/CategoryView";
import { ExchangeView } from "@/components/drill/ExchangeView";

export default function CategoryPage() {
  const { category } = useParams<{ category: string }>();
  return category === "exchange" ? <ExchangeView /> : <CategoryView category={decodeURIComponent(category)} />;
}
