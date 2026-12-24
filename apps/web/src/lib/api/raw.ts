import "server-only";
import { cookies } from "next/headers";
import { getLocale } from "next-intl/server";
import { ORG_COOKIE, SESSION_COOKIE } from "../constants";
import { env } from "../env";
import type { ApiResult } from "./server";

type Method = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

interface Options {
  query?: Record<string, string | number | boolean | null | undefined>;
  body?: unknown;
  headers?: Record<string, string>;
  /** Do not send the organisation: the call is the person's own (wallet, candidate side). */
  personal?: boolean;
  /** Without the session: public endpoints (a share's presentation, a status list). */
  anonymous?: boolean;
}

/**
 * The API calls whose answers are open objects (reports, credentials, ops tasks): the same
 * {data, error, response} shape as the typed client, so `unwrap` and `settle` serve both.
 */
export async function call<T = Record<string, unknown>>(
  method: Method,
  path: string,
  { query, body, headers = {}, personal = false, anonymous = false }: Options = {},
): Promise<ApiResult<T>> {
  const jar = await cookies();
  const token = anonymous ? undefined : jar.get(SESSION_COOKIE)?.value;
  const org = jar.get(ORG_COOKIE)?.value;
  const url = new URL(`${env().API_INTERNAL_URL}${path}`);
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "") url.searchParams.set(key, String(value));
  }
  const sent: Record<string, string> = { Accept: "application/json", "Accept-Language": await getLocale(), ...headers };
  if (token) sent.Authorization = `Bearer ${token}`;
  if (org && !personal && !anonymous) sent["X-Resana-Org"] = org;
  if (body !== undefined) sent["Content-Type"] = "application/json";
  const response = await fetch(url, {
    method,
    headers: sent,
    body: body === undefined ? undefined : JSON.stringify(body),
    cache: "no-store",
    signal: AbortSignal.timeout(25_000),
  });
  const text = response.status === 204 ? "" : await response.text();
  let parsed: unknown;
  try {
    parsed = text ? JSON.parse(text) : undefined;
  } catch {
    parsed = undefined;
  }
  if (response.ok) return { data: (parsed ?? ({} as unknown)) as T, response };
  return { error: parsed, response };
}

/** The raw text of an answer (an SVG QR code, a CSV): null when the call failed. */
export async function callText(path: string, { personal = true }: { personal?: boolean } = {}): Promise<string | null> {
  const jar = await cookies();
  const token = jar.get(SESSION_COOKIE)?.value;
  const org = jar.get(ORG_COOKIE)?.value;
  const headers: Record<string, string> = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (org && !personal) headers["X-Resana-Org"] = org;
  const response = await fetch(`${env().API_INTERNAL_URL}${path}`, { headers, cache: "no-store" });
  return response.ok ? await response.text() : null;
}

/** A file the API answers with (an exported credential, a PDF): the bytes and the headers, or the problem. */
export async function callFile(
  path: string,
  { headers = {}, personal = true }: { headers?: Record<string, string>; personal?: boolean } = {},
): Promise<{ ok: true; body: ArrayBuffer; type: string } | { ok: false; status: number; problem?: unknown }> {
  const jar = await cookies();
  const token = jar.get(SESSION_COOKIE)?.value;
  const org = jar.get(ORG_COOKIE)?.value;
  const sent: Record<string, string> = { ...headers };
  if (token) sent.Authorization = `Bearer ${token}`;
  if (org && !personal) sent["X-Resana-Org"] = org;
  const response = await fetch(`${env().API_INTERNAL_URL}${path}`, { headers: sent, cache: "no-store" });
  if (response.ok)
    return {
      ok: true,
      body: await response.arrayBuffer(),
      type: response.headers.get("content-type") ?? "application/octet-stream",
    };
  return { ok: false, status: response.status, problem: await response.json().catch(() => undefined) };
}
