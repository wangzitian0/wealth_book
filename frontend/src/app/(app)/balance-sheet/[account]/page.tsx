"use client";

import { useParams } from "next/navigation";

import { AccountView } from "@/components/drill/AccountView";
import { type Group, GroupView } from "@/components/drill/GroupView";

export default function AccountPage() {
  const { account } = useParams<{ account: string }>();
  return account.startsWith("group-") ? <GroupView group={account.slice(6) as Group} /> : <AccountView id={account} />;
}
