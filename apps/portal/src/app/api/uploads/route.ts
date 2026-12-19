import { cookies } from "next/headers";
import type { NextRequest } from "next/server";
import { SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";

const LIMIT = 10 * 1024 * 1024;

function problem(status: number, title: string): Response {
  return new Response(JSON.stringify({ type: "about:blank", title, status }), {
    status,
    headers: { "Content-Type": "application/problem+json", "Cache-Control": "no-store" },
  });
}

/** A card photo or a document, on to the API with the person's own token (it scans and encrypts it). */
export async function POST(request: NextRequest) {
  const origin = request.headers.get("origin");
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  if (origin ? new URL(origin).host !== host : request.headers.get("sec-fetch-site") !== "same-origin") {
    return problem(403, "Cross-site request refused");
  }
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return problem(401, "Sign in first");
  if (Number(request.headers.get("content-length") ?? 0) > LIMIT + 4096) return problem(413, "File too large");
  const form = await request.formData();
  const file = form.get("file");
  if (!(file instanceof File) || file.size > LIMIT) return problem(413, "File too large");
  const out = new FormData();
  out.set("file", file, file.name);
  out.set("kind", typeof form.get("kind") === "string" ? String(form.get("kind")) : "document");
  const upstream = await fetch(`${env().API_INTERNAL_URL}/v1/uploads`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}` },
    body: out,
    cache: "no-store",
    signal: AbortSignal.timeout(30_000),
  }).catch(() => undefined);
  if (!upstream) return problem(504, "The upload did not finish");
  return new Response(await upstream.text(), {
    status: upstream.status,
    headers: {
      "Content-Type": upstream.headers.get("content-type") ?? "application/json",
      "Cache-Control": "no-store",
    },
  });
}
