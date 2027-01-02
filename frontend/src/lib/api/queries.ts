// The data of the screens. A screen calls these hooks and hands what they give to components that only show it.

import { keepPreviousData, queryOptions, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import type { Target } from "@/components/reports/lines";
import { today } from "@/lib/period";
import { forgetTabs } from "@/lib/tabs";

import {
  addPhoto,
  answerFile,
  ask,
  changeAccount,
  changeTrade,
  get,
  patch,
  post,
  postForm,
  purgeFile,
  put,
  readFileAgain,
  removeAccount,
  removeConversation,
  removeDraft,
  removeFile,
  removeCategoryNode,
  removePayeeRule,
  removeRate,
  removeTag,
  removeTotal,
  removeTrade,
  removeValuation,
  removeWithheld,
  unlockFile,
  upload,
  type Said,
} from "./client";
import type { components } from "./schema";

export type FileState = components["schemas"]["FileOut"];
export type FileHeader = components["schemas"]["FileHeaderOut"];
export type SourceRow = components["schemas"]["SourceRowOut"];
export type Coverage = components["schemas"]["CoverageList"];
export type BalanceSheet = components["schemas"]["BalanceSheet"];
export type IncomeStatement = components["schemas"]["IncomeStatement"];
export type CashFlow = components["schemas"]["CashFlow"];
export type Overview = components["schemas"]["Overview"];
export type NetWorth = components["schemas"]["NetWorth"];
export type Behind = components["schemas"]["Behind"];
export type Point = components["schemas"]["PointOut"];
export type Holdings = components["schemas"]["Holdings"];
export type AssetRow = components["schemas"]["AssetRow"];
export type Asset = components["schemas"]["Asset"];
/** Which thing: the symbol of a security, or the kind and name of anything else. */
export type AssetAsked = { symbol: string } | { kind: string; name: string };
export type ExchangeRates = components["schemas"]["ExchangeRates"];
export type NewRate = components["schemas"]["Rate"];
export type Quality = components["schemas"]["Quality"];
export type Package = components["schemas"]["Package"];
export type PackageSummary = components["schemas"]["PackageSummary"];
export type PackageReadiness = components["schemas"]["Status"];
export type PackageDocument = Package["document"];
export type Category = components["schemas"]["CategoryOut"];
export type CategoryNode = components["schemas"]["CategoryNode"];
export type Word = components["schemas"]["Word"];
export type BookRow = components["schemas"]["BookRowOut"];
export type Account = components["schemas"]["AccountOut"];
export type TransactionSummary = components["schemas"]["TransactionSummary"];
export type Transaction = components["schemas"]["TransactionOut"];
export type Evidence = components["schemas"]["EvidenceOut"];
export type ChangeSaid =
  | components["schemas"]["CategoryChange"]
  | components["schemas"]["SplitChange"]
  | components["schemas"]["VoidChange"]
  | components["schemas"]["TagChange"]
  | components["schemas"]["AloneChange"]
  | components["schemas"]["MergeChange"]
  | components["schemas"]["RemarkChange"]
  | components["schemas"]["PairChange"]
  | components["schemas"]["AmountChange"]
  | components["schemas"]["DayChange"]
  | components["schemas"]["ReviewedChange"]
  | components["schemas"]["CashChange"];
export type JournalEntry = components["schemas"]["EntryOut"];
export type NewEntry = components["schemas"]["TypedEntry"];
export type NotedTotal = components["schemas"]["TotalOut"];
export type NewTotal = components["schemas"]["NewTotal"];
export type NewAccount = components["schemas"]["NewAccount"];
export type AccountChanges = components["schemas"]["AccountChanges"];
export type KindSuggestions = components["schemas"]["KindSuggestions"];
export type NewOpeningBalances = Omit<components["schemas"]["OpeningBalances"], "memo">;
export type Message = components["schemas"]["MessageOut"];
export type Proposal = components["schemas"]["Proposal"];
export type Conversation = components["schemas"]["ConversationOut"];
export type Valuations = components["schemas"]["ValuationList"];
export type Valuation = components["schemas"]["ValuationOut"];
export type Dividend = components["schemas"]["DividendOut"];
export type Withheld = components["schemas"]["Withheld"];
export type RecordedDividend = components["schemas"]["RecordedDividend"];
export type Price = components["schemas"]["Price"];
export type TradeList = components["schemas"]["TradeList"];
export type NewTrade = components["schemas"]["TradeIn"];
export type Allocation = components["schemas"]["Allocation"];
export type Performance = components["schemas"]["Performance"];
export type Judging = components["schemas"]["JudgingOut"];
export type AiSettings = Pick<components["schemas"]["SettingsChanges"], "ai_classification" | "look_budget_tokens">;

// --- who is signed in

export function useUser() {
  return useQuery({ queryKey: ["me"], queryFn: () => get("/auth/me") });
}

export function useSignIn(onSignedIn: () => void) {
  return useMutation({
    mutationFn: async ({
      email,
      password,
      displayName,
      create,
    }: {
      email: string;
      password: string;
      displayName?: string;
      create: boolean;
    }) => {
      if (create) {
        const cleaned = (displayName?.trim() || email.split("@")[0] || "Household").slice(0, 40);
        await post("/auth/register", {
          email,
          password,
          display_name: cleaned,
          is_active: null,
          is_superuser: null,
          is_verified: null,
        });
      }
      await postForm("/auth/login", { username: email, password }); // the session stays in an HttpOnly cookie
    },
    onSuccess: onSignedIn,
  });
}

export function useSignOut() {
  return useMutation({
    mutationFn: () => post("/auth/logout"),
    // A new document, once: the next person at this browser finds nothing of this one in memory.
    onSuccess: () => {
      sessionStorage.clear(); // nor in what the tab kept, as answers that were not saved
      forgetTabs();
      window.location.assign("/login");
    },
  });
}

// --- files

/** A file that is still on its way into the books. One that failed is too, until the step that follows it has run:
 * the last file of an upload is the one after which the payers are sorted. */
export const inProgress = (file: FileState) => !file.booked;

export function useFiles() {
  return useQuery({
    queryKey: ["files"],
    queryFn: async () => (await get("/files", { limit: 500 })).items,
    refetchInterval: (query) => (query.state.data?.some(inProgress) ? 2000 : false),
  });
}

export function useFile(id: string) {
  return useQuery({
    queryKey: ["files", id],
    queryFn: () => get(`/files/${id}` as "/files/{file_id}"),
    refetchInterval: (query) => (query.state.data && inProgress(query.state.data) ? 2000 : false),
  });
}

/** What was read from a file: its accounts and its rows. Asked anew when the file moves on. */
export function useFileReading(file: FileState | undefined) {
  return useQuery({
    queryKey: ["reports", "reading", file?.id, file?.stage_at, file?.booked],
    queryFn: async () => {
      const of = { file_id: file!.id };
      const [headers, rows] = await Promise.all([
        get("/file-headers", of),
        get("/source-rows", { ...of, limit: "5000" }),
      ]);
      return { headers: headers.items, rows: rows.items.filter((row) => row.transaction) };
    },
    enabled: file !== undefined,
    placeholderData: keepPreviousData,
  });
}

/** What each account of each file opens and closes with, for the list of files. Asked anew when a file moves on. */
export function useFileHeaders(files: FileState[] | undefined) {
  return useQuery({
    queryKey: ["reports", "file-headers", files?.map((file) => [file.id, file.stage_at, file.booked])],
    queryFn: async () => (await get("/file-headers")).items,
    enabled: files !== undefined,
    placeholderData: keepPreviousData,
  });
}

// The banks that the old app offered; a person can name any other.
const BANKS = [
  "DBS",
  "OCBC",
  "UOB",
  "HSBC",
  "Citibank",
  "Standard Chartered",
  "Chase",
  "Bank of America",
  "Wells Fargo",
  "American Express",
];

/** The names that a bank can be chosen from: those that the files of the person have, then the usual ones. */
export function useBanks() {
  const headers = useQuery({
    queryKey: ["reports", "banks"],
    queryFn: async () => (await get("/file-headers")).items,
  });
  const own = (headers.data ?? []).flatMap((header) => header.institution ?? []);
  return [...new Set([...own.sort(), ...BANKS])];
}

/** Each attempt to read a file, asked anew when its stage moves. */
export function useAttempts(file: FileState | undefined) {
  return useQuery({
    queryKey: ["files", file?.id, "readings", file?.stage_at],
    queryFn: async () => (await get(`/files/${file!.id}/readings` as "/files/{file_id}/readings")).items,
    enabled: file !== undefined,
  });
}

/** How many pages of a file can be looked at. A locked one shows none until it is opened. */
export function usePages(file: FileState | undefined) {
  return useQuery({
    queryKey: ["files", file?.id, "pages"],
    queryFn: () => get(`/files/${file!.id}/pages` as "/files/{file_id}/pages"),
    enabled: file !== undefined && !file.locked,
  });
}

/** What the books say of each row of a file. Its key is under "reports": an answer makes it old. */
export function useBookRows(file: FileState | undefined) {
  return useQuery({
    queryKey: ["reports", "book-rows", file?.id, file?.stage_at, file?.booked],
    queryFn: async () => (await get("/book-rows", { file_id: file!.id })).items,
    enabled: file !== undefined,
    placeholderData: keepPreviousData,
  });
}

/** What the files cover of each account. Its key is under "reports": what makes a report old makes this old. */
export function useCoverage(enabled = true) {
  return useQuery({
    queryKey: ["reports", "statements-held"],
    queryFn: () => get("/accounts/coverage", { as_of_date: today() }),
    enabled,
  });
}

/** The reports are read again when a file gets into the books, without a reload. */
export function useRefreshReportsWhenFilesFinish() {
  const client = useQueryClient();
  const { data } = useFiles();
  const waiting = useRef<string[]>([]);
  useEffect(() => {
    const now = (data ?? []).filter(inProgress).map((file) => file.id);
    if (waiting.current.some((id) => !now.includes(id)))
      void client.invalidateQueries({ queryKey: ["reports"] }, { cancelRefetch: false });
    waiting.current = now;
  }, [data, client]);
}

/** What a person does with a file: the list and the reports are asked anew afterwards. */
function useFileAction<Given>(action: (given: Given) => Promise<unknown>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: action,
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["files"] });
      void client.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

export function useDeleteFile() {
  return useFileAction((file: FileState) => removeFile(file.id));
}

/** The files that were deleted and are still kept: each can be restored, or purged for good. */
export function useDeletedFiles() {
  return useQuery({
    queryKey: ["files", "deleted"],
    queryFn: async () => (await get("/files", { limit: 500, deleted: true })).items,
  });
}

export function useRestoreFile() {
  return useFileAction((file: FileState) => post(`/files/${file.id}/restore` as "/files/{file_id}/restore"));
}

export function usePurgeFile() {
  return useFileAction((file: FileState) => purgeFile(file.id));
}

export function useReadFileAgain() {
  return useFileAction(({ file, said = {} }: { file: FileState; said?: Said }) => readFileAgain(file.id, said));
}

export function useAnswerFile() {
  return useFileAction(({ fileId, said }: { fileId: string; said: Said }) => answerFile(fileId, said));
}

export function useUnlockFile() {
  return useFileAction(({ file, password }: { file: FileState; password: string }) => unlockFile(file.id, password));
}

const MAX_FILE_BYTES = 10 * 1024 * 1024;

export interface Upload {
  key: number;
  file: File;
  said: Said;
  state: "waiting" | "sending" | "failed";
  reason?: string;
}

/** The files that were chosen and are not on the server yet. They are sent one after the other. */
export function useUploads() {
  const client = useQueryClient();
  const [uploads, setUploads] = useState<Upload[]>([]);
  const queue = useRef(Promise.resolve());
  const lastKey = useRef(0);

  const change = (key: number, to: Partial<Upload>) =>
    setUploads((all) => all.map((each) => (each.key === key ? { ...each, ...to } : each)));
  const remove = (key: number) => setUploads((all) => all.filter((each) => each.key !== key));

  async function send({ key, file, said }: Upload) {
    change(key, { state: "sending" });
    let sent: string;
    try {
      // The server answers a body over its bound before it has read it, and the reason can get lost on the way.
      if (file.size > MAX_FILE_BYTES) throw new Error("A file is at most 10 MB");
      sent = (await upload("/files", file, said)).id;
    } catch (error) {
      change(key, { state: "failed", reason: (error as Error).message });
      return;
    }
    // A list that was asked for before the upload would not have the file: ask anew.
    await client.cancelQueries({ queryKey: ["files"] });
    await client.invalidateQueries({ queryKey: ["files"] });
    // A file that is booked by now was never seen on its way, so nothing else reads the reports again for it. One that
    // is not booked yet is in the list that was just read, and is seen to get there.
    const booked = client.getQueryData<FileState[]>(["files"])?.some((of) => of.id === sent && !inProgress(of));
    if (booked) void client.invalidateQueries({ queryKey: ["reports"] }, { cancelRefetch: false });
    remove(key);
  }

  const enqueue = (each: Upload) => {
    queue.current = queue.current.then(() => send(each));
  };

  return {
    uploads,
    add(files: File[], said: Said) {
      const added: Upload[] = files.map((file) => ({ key: ++lastKey.current, file, said, state: "waiting" }));
      setUploads((all) => [...all, ...added]);
      added.forEach(enqueue);
    },
    resend(each: Upload) {
      change(each.key, { state: "waiting", reason: undefined });
      enqueue(each);
    },
    remove,
  };
}

/** The accounts that a person can say a file is of: those in use that files are of, and those that they made, of
 * what is had or owed. */
export function useFileTargets() {
  return useQuery({
    queryKey: ["reports", "all-accounts"],
    queryFn: async () => (await get("/accounts")).items,
    select: (items) =>
      items.filter(
        (of) => of.active && (of.type === "asset" || of.type === "liability") && (of.made || of.file_ids.length > 0),
      ),
  });
}

// --- the journal, and what a person types into the books. Their keys are under "reports" too.

export function useAccounts() {
  return useQuery({ queryKey: ["reports", "all-accounts"], queryFn: async () => (await get("/accounts")).items });
}

export type JournalShown = "typed" | "draft" | "void";

/** The newest typed entries of what is shown, at most `limit` of them. Typed begins with the drafts. */
export function useJournal(shown: JournalShown, limit: number) {
  return useQuery({
    queryKey: ["reports", "journal", shown, limit],
    queryFn: async () => {
      const of = async (asked: object) =>
        (await get("/journal-entries", { ...asked, limit: String(limit) })).items;
      if (shown === "void") return of({ status: "void" });
      if (shown === "draft") return of({ status: "draft" });
      const posted = of({ newest_first: true, typed: true });
      return (await Promise.all([of({ status: "draft" }), posted])).flat().slice(0, limit);
    },
    placeholderData: keepPreviousData,
  });
}

/** The newest entries that have a line on one account. */
export function useAccountEntries(accountId: string) {
  return useQuery({
    queryKey: ["reports", "journal", "account", accountId],
    queryFn: async () =>
      (await get("/journal-entries", { account_id: accountId, newest_first: true, limit: "10" })).items,
  });
}

/** For a form, as it saves: it says so, and empties, as soon as the write is answered. Every report is read again behind
 * it, which can take seconds. What a form starts from must not be what was there before: it is shut while that is read. */
function useFormSave<Given, Answered = unknown>(save: (given: Given) => Promise<Answered>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: save,
    onSuccess: () => void client.invalidateQueries({ queryKey: ["reports"] }),
  });
}

/** For a button or a switch on what is listed: the list is what says that it is done, and stays locked until it is read
 * again. What a person types changes the books before the answer comes. */
function useBooksChange<Given, Answered = unknown>(change: (given: Given) => Promise<Answered>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    // The count of what is open is asked anew beside the lists: it takes longer than they do.
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["reports", "to-confirm"] });
      return client.invalidateQueries({ queryKey: ["reports"], predicate: ({ queryKey }) => queryKey[1] !== "to-confirm" });
    },
  });
}

/** `listed`: what asked goes on to choose the account in a list, so it is done once the list has it. */
export function useCreateAccount({ listed = true } = {}) {
  const create = (account: NewAccount) => post("/accounts", account);
  const waiting = useBooksChange(create);
  const saved = useFormSave(create);
  return listed ? waiting : saved;
}

export function useChangeAccount() {
  return useFormSave(({ id, changes }: { id: string; changes: AccountChanges }) => changeAccount(id, changes));
}

export function useDeleteAccount() {
  return useBooksChange((id: string) => removeAccount(id));
}

/** Say that two accounts are one: the files of both are of `into` then. */
export function useMergeAccount() {
  return useBooksChange(({ id, into }: { id: string; into: string }) =>
    post(`/accounts/${id}/merge` as "/accounts/{account_id}/merge", { into_id: into }),
  );
}

export function useUnmergeAccount() {
  return useBooksChange((id: string) => post(`/accounts/${id}/unmerge` as "/accounts/{account_id}/unmerge"));
}

/** Say of a balance that a later statement leaves out: still there, or closed. Null takes it back. */
export function useAnswerOmitted() {
  return useBooksChange(({ id, answer }: { id: string; answer: "still" | "closed" | null }) =>
    post(`/accounts/${id}/omitted` as "/accounts/{account_id}/omitted", { answer }),
  );
}

/** Say whether a name is of this balance, or of one of its own. Null takes it back. */
export function useAnswerFiling() {
  return useBooksChange(({ id, name, answer }: { id: string; name: string; answer: "same" | "apart" | null }) =>
    post(`/accounts/${id}/filing` as "/accounts/{account_id}/filing", { name, answer }),
  );
}

export function useOpeningBalances() {
  return useFormSave((balances: NewOpeningBalances) =>
    put("/accounts/opening-balances", { ...balances, memo: "Opening balance" }),
  );
}

export function useSuggestKinds() {
  return useFormSave(() => post("/accounts/kind-suggestions"));
}

export function useTypeEntry() {
  return useFormSave((entry: NewEntry) => post("/journal-entries", entry));
}

export function usePostEntry() {
  return useBooksChange((id: string) => post(`/journal-entries/${id}/post` as "/journal-entries/{entry_id}/post"));
}

export function useDeleteDraft() {
  return useBooksChange((id: string) => removeDraft(id));
}

export function useVoidEntry() {
  return useBooksChange(({ id, reason }: { id: string; reason: string }) =>
    post(`/journal-entries/${id}/void` as "/journal-entries/{entry_id}/void", { reason }),
  );
}

export function useRestoreEntry() {
  return useBooksChange((id: string) => post(`/journal-entries/${id}/restore` as "/journal-entries/{entry_id}/restore"));
}

export function useNotedTotals() {
  return useQuery({
    queryKey: ["reports", "noted-totals"],
    queryFn: async () => (await get("/noted-totals")).items,
  });
}

export function useNoteTotal() {
  return useFormSave((total: NewTotal) => post("/noted-totals", total));
}

export function useVoidTotal() {
  return useBooksChange((id: string) => removeTotal(id));
}

// --- transactions: each movement of money once. Their keys are under "reports" too.

export function useTransactions() {
  return useQuery({
    queryKey: ["reports", "transactions"],
    queryFn: async () => (await get("/transactions", { limit: "5000" })).items,
    placeholderData: keepPreviousData,
  });
}

export type TransactionList = components["schemas"]["TransactionList"];

export interface Narrowed {
  start?: string;
  end?: string;
  status?: "to_look" | "changed" | "paired";
  /** Labels, and nodes of the category tree. */
  tag_id?: string[];
  node?: string[];
  group_by?: "category" | "label";
  /** The group of labels that `group_by` label goes by. */
  group_id?: string;
}

/** The movements that stand under what was chosen, what they add up to and in which groups. */
export function useNarrowed(asked: Narrowed, enabled: boolean) {
  return useQuery({
    enabled,
    queryKey: ["reports", "transactions", asked],
    queryFn: () => get("/transactions", { ...asked, limit: "5000" }),
    placeholderData: keepPreviousData,
  });
}

export type CashBridge = components["schemas"]["wealth_book__api__cash_bridge__CashBridge"];

export function useCashBridge(start: string, end: string, currency?: string, group?: string, enabled = true) {
  return useQuery({
    queryKey: ["reports", "cash-flow", "bridge", start, end, currency, group],
    queryFn: () => get("/reports/cash-flow/bridge", { start_date: start, end_date: end, view: currency, group_id: group }),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useTransaction(id: string) {
  return useQuery({
    queryKey: ["reports", "transaction", id],
    queryFn: async () =>
      (await get(`/transactions/${id}` as "/transactions/{transaction_id}")) as Transaction,
  });
}

/** `listed` false: what asked says itself that it is done, and does not show the transaction. */
export function useSayOfTransaction(id: string, { listed = true } = {}) {
  const say = (said: ChangeSaid) => post(`/transactions/${id}/words` as "/transactions/{transaction_id}/words", said);
  const waiting = useBooksChange(say);
  const saved = useFormSave(say);
  return listed ? waiting : saved;
}

export function useAddPhoto(id: string) {
  return useBooksChange(({ file, text }: { file: File; text: string }) => addPhoto(id, file, text));
}

/** Keep what a person answered to a proposal of the chat, so that its card does not ask again. */
export function useAnswerProposal(messageId: string, number: number) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (answer: "done" | "left") =>
      post(`/chat/messages/${messageId}/proposals/${number}` as "/chat/messages/{message_id}/proposals/{number}", {
        answer,
      }),
    onSuccess: () => client.invalidateQueries({ queryKey: ["chat"] }),
  });
}

export function useUndoOfTransaction(id: string, { listed = true } = {}) {
  const undo = (undone: components["schemas"]["Undo"]) =>
    post(`/transactions/${id}/undo` as "/transactions/{transaction_id}/undo", undone);
  const waiting = useBooksChange(undo);
  const saved = useFormSave(undo);
  return listed ? waiting : saved;
}

// --- payers and what is open. Their keys are under "reports": what makes a report old makes these lists old.

/** The one list of what is open. The navigation counts it, Home names its first point, and its page shows it. */
export function useToConfirm(enabled = true) {
  return useQuery({
    queryKey: ["reports", "to-confirm"],
    queryFn: async () => (await get("/to-confirm")).items,
    enabled,
  });
}

export function usePayers() {
  return useQuery({ queryKey: ["reports", "payers"], queryFn: async () => (await get("/payers")).items });
}

/** Whether the payers are being judged again, asked for until they are. Then what the books add up is read again. */
export function useJudging() {
  const client = useQueryClient();
  const judging = useQuery({
    queryKey: ["judging"],
    queryFn: () => get("/payers/judging"),
    refetchInterval: (query) => (query.state.data?.running ? 2000 : false),
  });
  const running = judging.data?.running;
  const ran = useRef(false);
  useEffect(() => {
    if (ran.current && running === false) void client.invalidateQueries({ queryKey: ["reports"] });
    ran.current = running === true;
  }, [running, client]);
  return judging;
}

export function useJudgeAgain() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => post("/payers/judging"),
    onSuccess: (judging) => client.setQueryData(["judging"], judging),
  });
}

export type Tag = components["schemas"]["ListedTag"];
export type Filed = components["schemas"]["FiledOut"];
export type Judged = components["schemas"]["JudgedOut"];

const tagList = queryOptions({
  queryKey: ["reports", "tags"],
  queryFn: () => get("/tags"),
  refetchInterval: (query) => (query.state.data?.judging ? 2000 : false),
});

/** The labels, a parent before its children, and what the model judged of them. While it is judging they are read
 * again, and when it ends so is what the books add up. */
export function useTags() {
  const client = useQueryClient();
  const list = useQuery(tagList);
  const judging = list.data?.judging;
  const ran = useRef(false);
  useEffect(() => {
    if (ran.current && judging === false) void client.invalidateQueries({ queryKey: ["reports"] });
    ran.current = judging === true;
  }, [judging, client]);
  return {
    data: list.data?.items,
    judged: list.data?.judged ?? [],
    judging: Boolean(judging),
    error: list.error,
  };
}

function useTagChange<Given>(change: (given: Given) => Promise<unknown>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSuccess: () => client.invalidateQueries({ queryKey: ["reports"] }),
  });
}

export function useAddTag() {
  return useFormSave((said: components["schemas"]["NewTag"]) => post("/tags", said));
}

/** Another name for a label, or whether a group takes several labels of a transaction. */
export function useChangeTag() {
  return useTagChange(({ id, ...changes }: { id: string } & components["schemas"]["TagChanges"]) =>
    patch(`/tags/${id}` as "/tags/{tag_id}", changes),
  );
}

export function useRemoveTag() {
  return useTagChange((id: string) => removeTag(id));
}

export function useUndoJudged() {
  return useTagChange((id: string) => post(`/tags/judged/${id}/undo` as "/tags/judged/{run_id}/undo"));
}

/** What a person said every movement of a payee is. */
export function usePayeeRules() {
  return useQuery({ queryKey: ["reports", "payee-rules"], queryFn: async () => (await get("/payee-rules")).items });
}

export function useForgetRule() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => removePayeeRule(id),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["reports"] }),
        client.invalidateQueries({ queryKey: ["categories"] }),
      ]),
  });
}

export function useCategories() {
  return useQuery({ queryKey: ["categories"], queryFn: async () => (await get("/categories")).items });
}

/** The category tree of the chosen accounting standard, with the person's own nodes. */
export function useCategoryTree() {
  return useQuery({ queryKey: ["categories", "tree"], queryFn: async () => (await get("/categories")).nodes });
}

function useNodeChange<Given>(change: (given: Given) => Promise<unknown>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: change,
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["reports"] }),
        client.invalidateQueries({ queryKey: ["categories"] }),
      ]),
  });
}

export function useAddCategoryNode() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (node: components["schemas"]["NewCategoryNode"]) => post("/category-nodes", node),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["reports"] });
      void client.invalidateQueries({ queryKey: ["categories"] });
    },
  });
}

export function useRemoveCategoryNode() {
  return useNodeChange((id: string) => removeCategoryNode(id));
}

/** The words of a person on payers and on movements, given at once. The books follow before the answer comes. */
export function useSay() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (items: Word[]) => put("/judgements", { items }),
    // An answer can make an account, which the categories list.
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ["reports"] }),
        client.invalidateQueries({ queryKey: ["categories"] }),
      ]),
  });
}

// --- settings

export function useSettings() {
  return useQuery({ queryKey: ["settings"], queryFn: () => get("/settings") });
}

/** Another base currency: the server works the books out anew before it answers. */
export function useSaveBaseCurrency() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (said: { base_currency: string; default_currency: string | null }) => patch("/settings", said),
    onSuccess: (saved) => {
      client.setQueryData(["settings"], saved);
      void client.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

/** Which standard's upper levels the statements stand under. */
export function useSaveStandard() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (accounting_standard: "HK" | "US") => patch("/settings", { accounting_standard }),
    onSuccess: (saved) => {
      client.setQueryData(["settings"], saved);
      void client.invalidateQueries({ queryKey: ["reports"] });
      void client.invalidateQueries({ queryKey: ["categories"] });
    },
  });
}

// --- typed values

export function useValuations() {
  return useQuery({ queryKey: ["reports", "valuations"], queryFn: () => get("/valuations") });
}

export function useSaveValuation() {
  return useFormSave((typed: Omit<Valuation, "id">) => put("/valuations", typed));
}

export function useDeleteValuation() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: removeValuation,
    onSuccess: () => client.invalidateQueries({ queryKey: ["reports"] }),
  });
}

// --- exchange rates

export function useExchangeRates() {
  return useQuery({ queryKey: ["reports", "exchange-rates"], queryFn: () => get("/exchange-rates") });
}

export function useSaveRate() {
  return useFormSave((rate: NewRate) => put("/exchange-rates", rate));
}

/** Take back a rate that a person set: the fetched one of the day, if any, counts again. */
export function useRemoveRate() {
  return useBooksChange(({ currency, day }: { currency: string; day: string }) => removeRate(currency, day));
}

// --- prices

export function useSavePrice() {
  return useFormSave((price: Price) => put("/prices", price));
}

/** Ask the market for the price of what is held. */
export function useFetchPrices() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => post("/prices/fetch"),
    // Not awaited: the page says what the market answered, and reads the reports again beside it.
    onSuccess: () => void client.invalidateQueries({ queryKey: ["reports"] }),
  });
}

// --- trades

/** The typed trades, with the lots as they were at the end of `asOf`. */
export function useTrades(asOf: string) {
  return useQuery({
    queryKey: ["reports", "trades", asOf],
    queryFn: () => get("/trades", { as_of_date: asOf }),
    placeholderData: keepPreviousData,
  });
}

/** Type a trade, or with the id of one, say it anew. */
export function useSaveTrade() {
  return useFormSave(({ id, ...trade }: NewTrade & { id?: string }) =>
    id ? changeTrade(id, trade) : post("/trades", trade),
  );
}

// --- assets: each thing beside the money, once. The server says what each is worth.

export function useAssets() {
  return useQuery({ queryKey: ["reports", "assets"], queryFn: () => get("/assets") });
}

export function useAsset(asked: AssetAsked) {
  return useQuery({ queryKey: ["reports", "asset", asked], queryFn: () => get("/assets/item", asked) });
}

/** Say whether a property is let or lived in. */
export function useSetUse() {
  return useBooksChange((said: { name: string; let: boolean }) => put("/assets/use", said));
}

export type NewAsset = components["schemas"]["NewAsset"];

/** What adding this asset would do with its payment; asked once there is one to try. Nothing is written. */
export function useForeseenPayment(asset: NewAsset | undefined) {
  return useQuery({
    queryKey: ["reports", "asset-preview", asset],
    queryFn: () => post("/assets/preview", asset!),
    enabled: asset !== undefined,
  });
}

export function useAddAsset() {
  return useFormSave((asset: NewAsset) => post("/assets", asset));
}

/** A person says whether a movement of the books is the payment of a trade. */
export function useSayPayment() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ trade, ...said }: { trade: string; entry_id: string; same: boolean }) =>
      post(`/trades/${trade}/payment` as "/trades/{trade_id}/payment", said),
    onSuccess: () => client.invalidateQueries({ queryKey: ["reports"] }),
  });
}

/** Which units the sales of a holding take, said afterwards. */
export function useSetMethod() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (said: { symbol: string; method: NewTrade["method"] & string }) => put("/trades/method", said),
    onSuccess: () => client.invalidateQueries({ queryKey: ["reports"] }),
  });
}

export function useDeleteTrade() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: removeTrade,
    onSuccess: () => client.invalidateQueries({ queryKey: ["reports"] }),
  });
}

// --- dividends

export function useDividends() {
  return useQuery({ queryKey: ["reports", "dividends"], queryFn: async () => (await get("/dividends")).items });
}

export function useSaveWithheld() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (withheld: Withheld) => put("/dividends", withheld),
    onSuccess: () => client.invalidateQueries({ queryKey: ["reports"] }),
  });
}

export function useRecordDividend() {
  return useFormSave((dividend: RecordedDividend) => post("/dividends", dividend));
}

export function useDeleteWithheld() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: removeWithheld,
    onSuccess: () => client.invalidateQueries({ queryKey: ["reports"] }),
  });
}

/** How the AI works for the person. It changes nothing that is in the books. */
export function useSaveAi() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (changes: AiSettings) => patch("/settings", changes),
    onSuccess: (saved) => client.setQueryData(["settings"], saved),
  });
}

// --- reports. They are asked once their days are known.

/** The first day of the books up to a day: where the period `All` starts. */
export function useFirstDay(asOf: string, enabled: boolean) {
  return useQuery({
    queryKey: ["reports", "coverage", asOf],
    queryFn: () => get("/reports/coverage", { as_of_date: asOf }),
    enabled,
  });
}

/** The currencies that a report can be read in. */
export function useCurrencies() {
  return useQuery({ queryKey: ["reports", "currencies"], queryFn: async () => (await get("/reports/currencies")).items });
}

/** `currency`: that the report adds up in; none is the base currency. */
export function useOverview(start: string, end: string, currency?: string, include_restricted = true, enabled = true) {
  return useQuery({
    enabled,
    queryKey: ["reports", "overview", start, end, currency, include_restricted],
    queryFn: () => get("/reports/overview", { start_date: start, end_date: end, currency, include_restricted }),
    placeholderData: keepPreviousData,
  });
}

export function useNetWorth(
  start: string,
  end: string,
  currency?: string,
  include_restricted = true,
  enabled = true,
  by?: "day" | "week" | "month",
) {
  return useQuery({
    enabled,
    queryKey: ["reports", "net-worth", start, end, currency, include_restricted, by],
    queryFn: () => get("/reports/net-worth", { start_date: start, end_date: end, currency, include_restricted, by }),
    placeholderData: keepPreviousData,
  });
}

export function useSeries(start: string, end: string, by: "day" | "week" | "month", currency?: string, enabled = true) {
  return useQuery({
    enabled,
    queryKey: ["reports", "series", start, end, by, currency],
    queryFn: () => get("/reports/series", { start_date: start, end_date: end, by, currency }),
    placeholderData: keepPreviousData,
  });
}

export function useBalanceSheet(asOf: string, currency?: string, include_restricted = true) {
  return useQuery({
    queryKey: ["reports", "balance-sheet", asOf, currency, include_restricted],
    queryFn: () => get("/reports/balance-sheet", { as_of_date: asOf, currency, include_restricted }),
    placeholderData: keepPreviousData,
  });
}

export function useIncomeStatement(
  start: string,
  end: string,
  currency?: string,
  filters: { account_type?: "income" | "expense"; tags?: string[] } = {},
) {
  return useQuery({
    queryKey: ["reports", "income-statement", start, end, currency, filters],
    queryFn: () => get("/reports/income-statement", { start_date: start, end_date: end, currency, ...filters }),
    placeholderData: keepPreviousData,
  });
}

/** `group`: the labels that it is laid out by; none is the first group. */
export function useCashFlow(start: string, end: string, currency?: string, group?: string, enabled = true) {
  return useQuery({
    queryKey: ["reports", "cash-flow", start, end, currency, group],
    queryFn: () => get("/reports/cash-flow", { start_date: start, end_date: end, currency, group_id: group }),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useHoldings(asOf: string, currency?: string, includeDisposed?: boolean) {
  return useQuery({
    // "Not disposed of" is one question, however it is asked: the bell and the portfolio share its answer.
    queryKey: ["reports", "holdings", asOf, currency, includeDisposed || undefined],
    queryFn: () =>
      get("/reports/holdings", { as_of_date: asOf, currency, include_disposed: includeDisposed ? "true" : undefined }),
    placeholderData: keepPreviousData,
  });
}

export function useQuality(asOf: string) {
  return useQuery({
    queryKey: ["reports", "quality", asOf],
    queryFn: () => get("/reports/quality", { as_of_date: asOf }),
    placeholderData: keepPreviousData,
  });
}

export function useAllocation(asOf: string, includeRestricted: boolean) {
  return useQuery({
    queryKey: ["reports", "allocation", asOf, includeRestricted],
    queryFn: () => get("/reports/allocation", { as_of_date: asOf, include_restricted: String(includeRestricted) }),
    placeholderData: keepPreviousData,
  });
}

export function usePerformance(end: string) {
  return useQuery({
    queryKey: ["reports", "performance", end],
    queryFn: () => get("/reports/performance", { end_date: end }),
    placeholderData: keepPreviousData,
  });
}

/** What the advisor brief is written from: the books as they are today, with this year so far. Nothing until all of it
 * is there: the brief does not say that all is well of what it has not read. */
export function useBrief(today: string) {
  const points = useToConfirm().data;
  const covered = useCoverage().data?.items;
  const held = useHoldings(today).data;
  const readiness = usePackageStatus(`${today.slice(0, 4)}-01-01`, today).data?.readiness;
  const quality = useQuality(today).data;
  return points && covered && held && readiness && quality ? { points, covered, held, readiness, quality } : undefined;
}

export type Brief = NonNullable<ReturnType<typeof useBrief>>;

// --- packages: reports that were frozen. Their keys are not under "reports": what changes the books leaves them alone.

export function usePackages() {
  return useQuery({ queryKey: ["packages"], queryFn: async () => (await get("/reports/packages")).items });
}

export function usePackage(id: string | null) {
  return useQuery({
    queryKey: ["packages", id],
    queryFn: () => get(`/reports/packages/${id}` as "/reports/packages/{package_id}"),
    enabled: id !== null,
  });
}

/** Whether a package of these days would be ready, and what is open. The books change it, so its key is theirs. */
export function usePackageStatus(start: string, end: string, currency?: string) {
  return useQuery({
    queryKey: ["reports", "package-status", start, end, currency],
    queryFn: () => get("/reports/packages/status", { start_date: start, end_date: end, currency }),
  });
}

/** What a package of these days would hold if it were frozen now, while it is looked at. */
export function usePackagePreview(asked: boolean, start: string, end: string, currency?: string) {
  return useQuery({
    queryKey: ["reports", "package-preview", start, end, currency],
    queryFn: () => get("/reports/packages/preview", { start_date: start, end_date: end, currency }),
    enabled: asked,
  });
}

export function useFreeze(onFrozen: (id: string) => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (period: { start_date: string; end_date: string; currency?: string }) =>
      post("/reports/packages", period),
    onSuccess: (made) => {
      client.setQueryData(["packages", made.id], made);
      void client.invalidateQueries({ queryKey: ["packages"], exact: true });
      onFrozen(made.id);
    },
  });
}

/** The entries behind a line of a report, while one is chosen. */
export function useBehind(target?: Target) {
  return useQuery({
    queryKey: ["reports", "behind", target?.path, target?.query],
    queryFn: () => get(target!.path, target!.query),
    enabled: target !== undefined,
  });
}

// --- the chat

export function useConversations() {
  return useQuery({ queryKey: ["chat"], queryFn: async () => (await get("/chat/sessions")).items });
}

const conversation = (id: string) => ({
  queryKey: ["chat", id],
  queryFn: async () => (await get(`/chat/sessions/${id}` as "/chat/sessions/{session_id}")).items,
});

export function useConversation(id: string | null) {
  return useQuery({ ...conversation(id ?? ""), enabled: id !== null });
}

/** A question on its way. `reply` is what has come of the answer; `onAnswered` gets the conversation that kept it. */
export function useAsk(onAnswered: (session: string) => void) {
  const client = useQueryClient();
  const [reply, setReply] = useState("");
  const asking = useMutation({
    mutationFn: ({ message, session }: { message: string; session: string | null }) => {
      setReply("");
      return ask(message, session, (text) => setReply((all) => all + text));
    },
    onSuccess: async (session) => {
      // Both are there before the conversation is shown, so that the answer does not blink away in between.
      await client.fetchQuery(conversation(session));
      await client.invalidateQueries({ queryKey: ["chat"], exact: true });
      onAnswered(session);
    },
  });
  return { ...asking, reply };
}

export function useDeleteConversation(onDeleted: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: removeConversation,
    onSuccess: async (_, id) => {
      await client.invalidateQueries({ queryKey: ["chat"], exact: true });
      onDeleted();
      client.removeQueries({ queryKey: ["chat", id] });
    },
  });
}

// --- the pages under a report

export function useAccountStatement(accountId: string, start: string, end: string, currency?: string, enabled = true) {
  return useQuery({
    queryKey: ["reports", "account", accountId, start, end, currency],
    queryFn: () => get("/reports/account", { account_id: accountId, start_date: start, end_date: end, currency }),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useCategoryStatement(category: string, start: string, end: string, currency?: string, enabled = true) {
  return useQuery({
    queryKey: ["reports", "category", category, start, end, currency],
    queryFn: () => get("/reports/income-statement/category", { category, start_date: start, end_date: end, currency }),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useExchangeSources(start: string, end: string, currency?: string, enabled = true) {
  return useQuery({
    queryKey: ["reports", "exchange", start, end, currency],
    queryFn: () => get("/reports/income-statement/exchange", { start_date: start, end_date: end, currency }),
    placeholderData: keepPreviousData,
    enabled,
  });
}

export function useTagStatement(
  tagId: string,
  start: string,
  end: string,
  currency?: string,
  enabled = true,
  untagged = false,
) {
  return useQuery({
    queryKey: ["reports", "tag", tagId, untagged, start, end, currency],
    queryFn: () => get("/reports/tag", { tag_id: tagId, start_date: start, end_date: end, currency, untagged }),
    placeholderData: keepPreviousData,
    enabled,
  });
}
