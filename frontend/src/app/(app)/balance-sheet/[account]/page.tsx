"use client";

import { useParams } from "next/navigation";

import { AccountView } from "@/components/drill/AccountView";

export default function AccountPage() {
  return <AccountView id={useParams<{ account: string }>().account} />;
}
