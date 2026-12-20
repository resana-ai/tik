import "server-only";
import { cookies } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { getLocale } from "next-intl/server";
import { SESSION_COOKIE } from "./constants";
import { env } from "./env";

/** RFC 9457 problem body of the API. */
export interface Problem {
  type: string;
  title: string;
  status: number;
  detail?: string | null;
  code?: string;
  [extra: string]: unknown;
}

export interface Answer<T> {
  ok: boolean;
  status: number;
  data?: T;
  problem?: Problem;
}

interface Options {
  body?: unknown;
  query?: Record<string, string | undefined>;
  /** Without the person's token: the pages of a referee or an HR contact have none. */
  anonymous?: boolean;
  stepUp?: string;
  headers?: Record<string, string>;
}

export async function hasSession(): Promise<boolean> {
  return (await cookies()).has(SESSION_COOKIE);
}

/** One call to this product's API, on the server, with the person's token when there is one. */
export async function call<T = Record<string, unknown>>(
  method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
  path: string,
  { body, query, anonymous = false, stepUp, headers = {} }: Options = {},
): Promise<Answer<T>> {
  const token = anonymous ? undefined : (await cookies()).get(SESSION_COOKIE)?.value;
  const url = new URL(`${env().API_INTERNAL_URL}${path}`);
  for (const [key, value] of Object.entries(query ?? {})) if (value) url.searchParams.set(key, value);
  const sent: Record<string, string> = { Accept: "application/json", "Accept-Language": await getLocale(), ...headers };
  if (token) sent.Authorization = `Bearer ${token}`;
  if (stepUp) sent["X-Step-Up-Token"] = stepUp;
  if (body !== undefined && !(body instanceof FormData)) sent["Content-Type"] = "application/json";
  let response: Response;
  try {
    response = await fetch(url, {
      method,
      headers: sent,
      body: body === undefined ? undefined : body instanceof FormData ? body : JSON.stringify(body),
      cache: "no-store",
      signal: AbortSignal.timeout(25_000),
    });
  } catch {
    return {
      ok: false,
      status: 503,
      problem: { type: "about:blank", title: "unreachable", status: 503, code: "unreachable" },
    };
  }
  const raw = response.status === 204 ? "" : await response.text();
  let parsed: unknown;
  try {
    parsed = raw ? JSON.parse(raw) : undefined;
  } catch {
    parsed = undefined;
  }
  if (response.ok) return { ok: true, status: response.status, data: (parsed ?? {}) as T };
  const problem = parsed && typeof parsed === "object" && "status" in parsed ? (parsed as Problem) : undefined;
  return { ok: false, status: response.status, problem };
}

/** The slug of a problem (`consent-required`, `token-invalid`): the last part of its `type`. */
export function slug(answer: Answer<unknown>): string {
  return answer.problem?.code ?? answer.problem?.type?.split("/").pop() ?? `http-${answer.status}`;
}

/** A page's own data: a signed-out person signs in, a missing or gone link is a clean page, anything else is an error. */
export function need<T>(answer: Answer<T>, returnTo: string): T {
  if (answer.status === 401) redirect(`/api/auth/login?returnTo=${encodeURIComponent(returnTo)}`);
  if (answer.status === 404) notFound();
  if (!answer.ok || answer.data === undefined) throw new Error(`API ${answer.status} ${slug(answer)}`);
  return answer.data;
}
