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
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map((item: { loc: string[]; msg: string }) => `${item.loc.at(-1)}: ${item.msg}`).join("; ");
  }
  return `Request failed with ${status}`;
}

async function send<Result>(path: string, init: RequestInit): Promise<Result> {
  const response = await fetch(`/api${path}`, init);
  if (response.status === 401 && window.location.pathname !== "/login") window.location.assign("/login");
  if (!response.ok) {
    // A body over the bound of the server is refused in plain text.
    throw new Error(reason(await response.json().catch(() => null), response.status));
  }
  return (response.status === 204 ? undefined : await response.json()) as Result;
}

export function get<Path extends PathWith<"get">>(path: Path, query: Query<paths[Path]["get"]> | object = {}) {
  const search = new URLSearchParams(
    Object.entries(query).filter(([, value]) => value !== undefined) as [string, string][],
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

export function readFileAgain(id: string, said: Said) {
  return send<undefined>(`/files/${id}/reading`, {
    method: "POST",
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

export function upload(path: "/files", file: File, said: Said) {
  const form = new FormData();
  form.append("file", file);
  for (const [name, value] of Object.entries(said)) if (value) form.append(name, value);
  return send<Answer<paths[typeof path]["post"]>>(path, { method: "POST", body: form });
}
