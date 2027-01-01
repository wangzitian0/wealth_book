// The page of an address, for the columns that are not the one of the address bar.

import BalanceSheetPage from "@/app/(app)/balance-sheet/page";
import CashFlowPage from "@/app/(app)/cash-flow/page";
import IncomeStatementPage from "@/app/(app)/income-statement/page";
import TransactionPage from "@/app/(app)/transactions/[id]/page";
import { AccountView } from "@/components/drill/AccountView";
import { CategoryView } from "@/components/drill/CategoryView";
import { ExchangeView } from "@/components/drill/ExchangeView";
import { type Group, GroupView } from "@/components/drill/GroupView";
import { SideView } from "@/components/drill/SideView";
import { TagView } from "@/components/drill/TagView";
import { Chosen } from "@/components/transactions/chosen";

export function pageAt(path: string): React.ReactNode {
  const [, screen, id] = path.split("/");
  if (screen === "balance-sheet") {
    if (!id) return <BalanceSheetPage />;
    return id.startsWith("group-") ? <GroupView group={id.slice(6) as Group} /> : <AccountView id={id} />;
  }
  if (screen === "income-statement") {
    if (!id) return <IncomeStatementPage />;
    if (id.startsWith("side-")) return <SideView side={id === "side-income" ? "income" : "expenses"} />;
    return id === "exchange" ? <ExchangeView /> : <CategoryView category={decodeURIComponent(id)} />;
  }
  if (screen === "cash-flow") return id ? <TagView id={id} /> : <CashFlowPage />;
  if (screen === "transactions" && id)
    return (
      <Chosen.Provider value={id}>
        <TransactionPage />
      </Chosen.Provider>
    );
  return null;
}
