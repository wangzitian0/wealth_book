"use client";

import { useParams } from "next/navigation";

import { CategoryView } from "@/components/drill/CategoryView";
import { ExchangeView } from "@/components/drill/ExchangeView";
import { SideView } from "@/components/drill/SideView";

export default function CategoryPage() {
  const { category } = useParams<{ category: string }>();
  if (category === "side-income" || category === "side-expenses")
    return <SideView side={category === "side-income" ? "income" : "expenses"} />;
  return category === "exchange" ? <ExchangeView /> : <CategoryView category={decodeURIComponent(category)} />;
}
