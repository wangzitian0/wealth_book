// The one place that speaks HTTP. Paths, parameters and answers are typed by `schema.ts`, which `make web-types`
// writes from the OpenAPI schema of the server.

import type { components, paths } from "./schema";

/** What a person says a file is of. */
export type Said = components["schemas"]["Said"];

type Json<Answer> = Answer extends { content: { "application/json": infer Body } } ? Body : undefined;
type Answer<Operation> = Operation extends { responses: infer Responses }
  ? Json<Responses[Extract<keyof Responses, 200 | 201 | 204>]>
  : never;
type Query<Operation> = Operation extends { parameters: { query?: infer Params } } ? Params : never;
type Body<Operation> = Operation extends { requestBody: { content: { "application/json": infer Sent } } }
  ? Sent
  : never;
type PathWith<Method extends "get" | "post" | "put" | "patch"> = {
  [Path in keyof paths]: paths[Path][Method] extends { responses: unknown } ? Path : never;
}[keyof paths];

/** What the server says is wrong: a sentence, or for a malformed request one entry for each field. */
function reason(body: unknown, status: number): string {
  const detail = (body as { detail?: unknown } | null)?.detail;
  if (typeof detail === "string") {
    if (detail === "LOGIN_BAD_CREDENTIALS") return "Invalid email or password";
    if (detail === "REGISTER_USER_ALREADY_EXISTS") return "An account with this email already exists";
    return detail;
  }
  if (detail && typeof detail === "object" && "reason" in detail) {
    const text = (detail as { reason?: unknown }).reason;
    if (typeof text === "string") return text;
  }
  if (Array.isArray(detail)) {
    // What is wrong with the address itself is said alone: the name of a part of it means nothing to a person.
    return detail
      .map((item: { loc: string[]; msg: string }) =>
        item.loc[0] === "path" ? item.msg : `${item.loc.at(-1)}: ${item.msg}`,
      )
      .join("; ");
  }
  return `Request failed with ${status}`;
}

/** A request that the server refused: its reason, and the status that says of what kind it is. */
export class Refused extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
  }
}

/** A request that the server took. What it refuses is thrown, with its reason. */
async function answer(path: string, init: RequestInit): Promise<Response> {
  const response = await fetch(`/api${path}`, init);
  if (response.status === 401 && window.location.pathname !== "/login") window.location.assign("/login");
  if (!response.ok) {
    // A body over the bound of the server is refused in plain text.
    throw new Refused(reason(await response.json().catch(() => null), response.status), response.status);
  }
  return response;
}

async function send<Result>(path: string, init: RequestInit): Promise<Result> {
  const response = await answer(path, init);
  return (response.status === 204 ? undefined : await response.json()) as Result;
}

export function get<Path extends PathWith<"get">>(path: Path, query: Query<paths[Path]["get"]> | object = {}) {
  const search = new URLSearchParams(
    Object.entries(query)
      .filter(([, value]) => value !== undefined)
      // A list is its name once for each of its values.
      .flatMap(([name, value]) => (Array.isArray(value) ? value : [value]).map((each) => [name, each as string])),
  ).toString();
  return send<Answer<paths[Path]["get"]>>(search ? `${path}?${search}` : path, {});
}

export function post<Path extends PathWith<"post">>(path: Path, body?: Body<paths[Path]["post"]>) {
  return send<Answer<paths[Path]["post"]>>(path, {
    method: "POST",
    headers: body === undefined ? {} : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
}

export function postForm(path: "/auth/login", fields: { username: string; password: string }) {
  return send<undefined>(path, {
    method: "POST",
    headers: { "Content-Type": "application/x-www-form-urlencoded" },
    body: new URLSearchParams(fields).toString(),
  });
}

export function readFileAgain(id: string, said: Said) {
  return send<undefined>(`/files/${id}/reading`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(said),
  });
}

/** Say what a file is of, without reading it again. */
export function answerFile(id: string, said: Said) {
  return send<undefined>(`/files/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(said),
  });
}

export function unlockFile(id: string, password: string) {
  return post(`/files/${id}/password` as "/files/{file_id}/password", { password });
}

export function removeFile(id: string) {
  return send<undefined>(`/files/${id}`, { method: "DELETE" });
}

/** Delete a file for good, its original included. */
export function purgeFile(id: string) {
  return send<undefined>(`/files/${id}?purge=true`, { method: "DELETE" });
}

/** A picture to keep with a transaction. It counts no money. */
export function addPhoto(transactionId: string, file: File, text: string) {
  const form = new FormData();
  form.append("file", file);
  if (text) form.append("text", text);
  return send<undefined>(`/transactions/${transactionId}/photos`, { method: "POST", body: form });
}

export function changeAccount(id: string, changes: components["schemas"]["AccountChanges"]) {
  return send<undefined>(`/accounts/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(changes),
  });
}

export function removeAccount(id: string) {
  return send<undefined>(`/accounts/${id}`, { method: "DELETE" });
}

export function removeDraft(id: string) {
  return send<undefined>(`/journal-entries/${id}`, { method: "DELETE" });
}

export function removeTotal(id: string) {
  return send<undefined>(`/noted-totals/${id}`, { method: "DELETE" });
}

export function removeValuation(id: string) {
  return send<undefined>(`/valuations/${id}`, { method: "DELETE" });
}

export function removeCategoryNode(id: string) {
  return send<undefined>(`/category-nodes/${id}`, { method: "DELETE" });
}

export function removePayeeRule(id: string) {
  return send<undefined>(`/payee-rules/${id}`, { method: "DELETE" });
}

export function removeTag(id: string) {
  return send<undefined>(`/tags/${id}`, { method: "DELETE" });
}

export function removeTrade(id: string) {
  return send<undefined>(`/trades/${id}`, { method: "DELETE" });
}

export function changeTrade(id: string, trade: components["schemas"]["TradeIn"]) {
  return send<undefined>(`/trades/${id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(trade),
  });
}

export function removeRate(currency: string, day: string) {
  return send<undefined>(`/exchange-rates?${new URLSearchParams({ currency, day })}`, { method: "DELETE" });
}

export function removeWithheld(id: string) {
  return send<undefined>(`/dividends/${id}`, { method: "DELETE" });
}

export function put<Path extends PathWith<"put">>(path: Path, body: Body<paths[Path]["put"]>) {
  return send<Answer<paths[Path]["put"]>>(path, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function patch<Path extends PathWith<"patch">>(path: Path, body: Body<paths[Path]["patch"]>) {
  return send<Answer<paths[Path]["patch"]>>(path, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
}

export function removeConversation(id: string) {
  return send<undefined>(`/chat/sessions/${id}`, { method: "DELETE" });
}

/** A question to the chat. `onText` gets the reply as it is written; what comes back is the id of the conversation. */
export async function ask(message: string, session_id: string | null, onText: (text: string) => void) {
  const question: Body<paths["/chat"]["post"]> = { message, session_id };
  const response = await answer("/chat", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(question),
  });
  // Server-sent events: `meta` (ignored), `delta` with a piece of the reply, then `done`, or `error` with why.
  const events = response.body!.pipeThrough(new TextDecoderStream()).getReader();
  let waiting = "";
  for (let read = await events.read(); !read.done; read = await events.read()) {
    const frames = (waiting + read.value).split("\n\n");
    waiting = frames.pop()!;
    for (const frame of frames) {
      const [name, data] = frame.split("\n");
      const said = JSON.parse(data.slice("data: ".length));
      if (name === "event: meta") continue;
      if (name === "event: delta") onText(said.text);
      else if (name === "event: done") return said.session_id as string;
      else throw new Error(said.error ?? said.detail);
    }
  }
  throw new Error("The answer broke off. Ask again.");
}

export function upload(path: "/files", file: File, said: Said) {
  const form = new FormData();
  form.append("file", file);
  for (const [name, value] of Object.entries(said)) if (value) form.append(name, String(value));
  return send<Answer<paths[typeof path]["post"]>>(path, { method: "POST", body: form });
}
