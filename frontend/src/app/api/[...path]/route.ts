// The browser speaks to one origin: this server hands /api/* on to the API at API_URL, which is read at run time.

import type { NextRequest } from "next/server";

const STRIP_REQUEST_HEADERS = [
  "host",
  "connection",
  "expect",
  // Strip untrusted forwarding headers so clients cannot spoof their IP or host.
  // `CF-Connecting-IP` is preserved for deployments that explicitly enable TRUST_PROXY.
  "x-forwarded-for",
  "x-forwarded-host",
  "x-forwarded-proto",
  "x-real-ip",
  "forwarded",
];

const STRIP_RESPONSE_HEADERS = ["content-encoding", "transfer-encoding", "connection"];

function downstreamHeaders(upstream: Headers): Headers {
  const headers = new Headers();
  upstream.forEach((value, key) => {
    const lower = key.toLowerCase();
    if (lower === "set-cookie" || STRIP_RESPONSE_HEADERS.includes(lower)) return;
    headers.append(key, value);
  });
  const cookies = typeof upstream.getSetCookie === "function" ? upstream.getSetCookie() : [];
  for (const cookie of cookies) headers.append("set-cookie", cookie);
  if (cookies.length === 0) {
    const single = upstream.get("set-cookie");
    if (single !== null) headers.append("set-cookie", single);
  }
  return headers;
}

async function forward(request: NextRequest): Promise<Response> {
  // Only the path and the query come from the request. The host is always the API's.
  const target = new URL(process.env.API_URL ?? "http://localhost:8000");
  target.pathname = request.nextUrl.pathname.slice("/api".length);
  target.search = request.nextUrl.search;
  const headers = new Headers(request.headers);
  for (const name of STRIP_REQUEST_HEADERS) headers.delete(name);
  try {
    const init = { method: request.method, headers, body: request.body, duplex: "half", redirect: "manual" };
    const answer = await fetch(target, init as RequestInit);
    const body = answer.status === 204 || answer.status === 205 || answer.status === 304 ? null : answer.body;
    return new Response(body, { status: answer.status, headers: downstreamHeaders(answer.headers) });
  } catch (error) {
    // While the API is down or restarting, the page still gets the error body it can read.
    console.error("The API did not answer:", error);
    const body = { error_id: "service_unavailable", detail: "The server is not reachable. Try again in a moment." };
    return Response.json(body, { status: 503 });
  }
}

export { forward as DELETE, forward as GET, forward as PATCH, forward as POST, forward as PUT };
