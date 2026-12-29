// The browser speaks to one origin: this server hands /api/* on to the API at API_URL, which is read at run time.

import type { NextRequest } from "next/server";

async function forward(request: NextRequest): Promise<Response> {
  // Only the path and the query come from the request. The host is always the API's.
  const target = new URL(process.env.API_URL ?? "http://localhost:8000");
  target.pathname = request.nextUrl.pathname.slice("/api".length);
  target.search = request.nextUrl.search;
  const headers = new Headers(request.headers);
  // They speak of the connection to this server. `fetch` refuses `expect`, which curl sends with a large body.
  for (const name of ["host", "connection", "expect"]) headers.delete(name);
  try {
    const init = { method: request.method, headers, body: request.body, duplex: "half", redirect: "manual" };
    const answer = await fetch(target, init as RequestInit);
    return new Response(answer.body, { status: answer.status, headers: answer.headers });
  } catch (error) {
    // While the API is down or restarting, the page still gets the error body it can read.
    console.error("The API did not answer:", error);
    const body = { error_id: "service_unavailable", detail: "The server is not reachable. Try again in a moment." };
    return Response.json(body, { status: 503 });
  }
}

export { forward as DELETE, forward as GET, forward as PATCH, forward as POST, forward as PUT };
