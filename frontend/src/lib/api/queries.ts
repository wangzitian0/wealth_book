// The data of the screens. A screen calls these hooks and hands what they give to components that only show it.

import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useRef, useState } from "react";

import { get, post, readFileAgain, removeFile, upload } from "./client";
import type { components } from "./schema";

export type FileState = components["schemas"]["FileOut"];
export type BalanceSheet = components["schemas"]["BalanceSheet"];
export type IncomeStatement = components["schemas"]["IncomeStatement"];
export type CashFlow = components["schemas"]["CashFlow"];
export type Point = components["schemas"]["PointOut"];

// --- who is signed in

export function useUser() {
  return useQuery({ queryKey: ["me"], queryFn: () => get("/auth/me") });
}

export function useSignIn(onSignedIn: () => void) {
  return useMutation({
    mutationFn: async ({ email, password, create }: { email: string; password: string; create: boolean }) => {
      if (create) await post("/auth/register", { email, password });
      await post("/auth/login", { email, password }); // the token stays in an HttpOnly cookie
    },
    onSuccess: onSignedIn,
  });
}

export function useSignOut(onSignedOut: () => void) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () => post("/auth/logout"),
    onSuccess: () => {
      client.clear(); // the next person at this browser sees nothing of this one
      onSignedOut();
    },
  });
}

// --- files

/** A file that is still on its way into the books. */
export const inProgress = (file: FileState) => file.stage !== "failed" && !(file.stage === "read" && file.booked);

export function useFiles() {
  return useQuery({
    queryKey: ["files"],
    queryFn: async () => (await get("/files", { limit: 500 })).items,
    refetchInterval: (query) => (query.state.data?.some(inProgress) ? 2000 : false),
  });
}

/** The reports are read again when a file gets into the books, without a reload. */
export function useRefreshReportsWhenFilesFinish() {
  const client = useQueryClient();
  const { data } = useFiles();
  const waiting = useRef<string[]>([]);
  useEffect(() => {
    const now = (data ?? []).filter(inProgress).map((file) => file.id);
    if (waiting.current.some((id) => !now.includes(id))) void client.invalidateQueries({ queryKey: ["reports"] });
    waiting.current = now;
  }, [data, client]);
}

/** What a person does with a file: the list and the reports are asked anew afterwards. */
function useFileAction(action: (id: string) => Promise<undefined>) {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (file: FileState) => action(file.id),
    onSuccess: () => {
      void client.invalidateQueries({ queryKey: ["files"] });
      void client.invalidateQueries({ queryKey: ["reports"] });
    },
  });
}

export function useDeleteFile() {
  return useFileAction(removeFile);
}

export function useReadFileAgain() {
  return useFileAction(readFileAgain);
}

const MAX_FILE_BYTES = 10 * 1024 * 1024;

export interface Upload {
  key: number;
  file: File;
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

  async function send({ key, file }: Upload) {
    change(key, { state: "sending" });
    try {
      // The server answers a body over its bound before it has read it, and the reason can get lost on the way.
      if (file.size > MAX_FILE_BYTES) throw new Error("A file is at most 10 MB");
      await upload("/files", file);
    } catch (error) {
      change(key, { state: "failed", reason: (error as Error).message });
      return;
    }
    // A list that was asked for before the upload would not have the file: ask anew.
    await client.cancelQueries({ queryKey: ["files"] });
    await client.invalidateQueries({ queryKey: ["files"] });
    remove(key);
  }

  const enqueue = (each: Upload) => {
    queue.current = queue.current.then(() => send(each));
  };

  return {
    uploads,
    add(files: File[]) {
      const added: Upload[] = files.map((file) => ({ key: ++lastKey.current, file, state: "waiting" }));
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

// --- what is open. Its key is under "reports": what makes a report old makes this list old.

export function useToConfirm() {
  return useQuery({ queryKey: ["reports", "to-confirm"], queryFn: async () => (await get("/to-confirm")).items });
}

// --- reports. Without a day, the server takes today and the start of that year.

export function useBalanceSheet(asOf?: string) {
  return useQuery({
    queryKey: ["reports", "balance-sheet", asOf],
    queryFn: () => get("/reports/balance-sheet", { as_of_date: asOf }),
    placeholderData: keepPreviousData,
  });
}

export function useIncomeStatement(from?: string, to?: string) {
  return useQuery({
    queryKey: ["reports", "income-statement", from, to],
    queryFn: () => get("/reports/income-statement", { start_date: from, end_date: to }),
    placeholderData: keepPreviousData,
  });
}

export function useCashFlow(from?: string, to?: string) {
  return useQuery({
    queryKey: ["reports", "cash-flow", from, to],
    queryFn: () => get("/reports/cash-flow", { start_date: from, end_date: to }),
    placeholderData: keepPreviousData,
  });
}
