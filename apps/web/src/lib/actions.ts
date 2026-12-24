import "server-only";
import { refresh } from "next/cache";
import { redirect } from "next/navigation";
import { getTranslations } from "next-intl/server";
import type { ActionResult } from "./action-result";
import { isProblem } from "./api/client";
import type { ApiResult } from "./api/server";

export { flag, int, list, pathId, rials, text } from "./form";

interface Issue {
  loc?: (string | number)[];
  msg?: string;
}

/**
 * Turn an API answer into an {@link ActionResult}: success refreshes the page's server data,
 * a problem keeps its localized title and per-field messages for the form.
 */
export async function settle<T>(result: ApiResult<T>, message?: string): Promise<ActionResult<T>> {
  const { data, error, response } = result;
  if (response.status === 401) redirect("/api/auth/refresh");
  if (response.ok) {
    refresh();
    return { ok: true, data, message };
  }
  const t = await getTranslations("errors");
  const problem = isProblem(error) ? error : undefined;
  const fields: Record<string, string> = {};
  for (const issue of (problem?.errors ?? []) as Issue[]) {
    const name = issue.loc?.at(-1);
    if (name !== undefined && issue.msg) fields[String(name)] = issue.msg;
  }
  return {
    ok: false,
    error: {
      status: response.status,
      title: problem?.title ?? t("genericTitle"),
      detail: problem?.detail,
      code: problem?.code,
      fields: Object.keys(fields).length ? fields : undefined,
    },
  };
}

/** A fresh Idempotency-Key, unless the form sent the one it rendered with (double-submit safe). */
export function idempotency(form?: FormData): { "Idempotency-Key": string } {
  const sent = form?.get("_idem");
  return { "Idempotency-Key": typeof sent === "string" && sent ? sent : crypto.randomUUID() };
}
