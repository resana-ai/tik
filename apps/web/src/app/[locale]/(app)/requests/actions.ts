"use server";

import { redirect } from "next/navigation";
import type { ActionResult } from "@/lib/action-result";
import { api } from "@/lib/api/client";
import { call } from "@/lib/api/raw";
import { idempotency, settle } from "@/lib/actions";
import { list, pathId, text } from "@/lib/form";
import { requestFilters } from "@/lib/request-views";

const TYPES = ["identity", "degree", "employment", "certificate", "reference"] as const;

/** Order a verification: from a package, or from a hand-picked list of checks. */
export async function createRequest(form: FormData): Promise<ActionResult<{ id: string }>> {
  const packageId = text(form, "package_id");
  const picked = list(form, "checks").filter((c): c is (typeof TYPES)[number] =>
    (TYPES as readonly string[]).includes(c),
  );
  const mobile = text(form, "mobile");
  const email = text(form, "email");
  if (!mobile && !email) {
    const title =
      form.get("return_locale") === "en"
        ? "Enter a mobile number or email address for the invitation."
        : "برای ارسال دعوت‌نامه، شمارهٔ همراه یا ایمیل را وارد کنید.";
    const summary = form.get("return_locale") === "en" ? "Contact details required" : "راه ارتباطی را مشخص کنید";
    return { ok: false, error: { status: 422, title: summary, fields: { candidate: title } } };
  }
  const checks = packageId
    ? undefined
    : picked.map((type) => ({
        type,
        count: 1,
        min_referees: 3,
        require_manager: type === "reference" && form.get("require_manager") === "on",
      }));
  const result = await (
    await api()
  ).POST("/v1/verification-requests", {
    headers: idempotency(form),
    body: {
      package_id: packageId || undefined,
      checks: checks ?? undefined,
      purpose: (text(form, "purpose") || "pre_employment") as "pre_employment",
      role_title: text(form, "role_title") || undefined,
      candidate: { name: text(form, "name") ?? "", mobile: mobile || undefined, email: email || undefined },
      external_ref: text(form, "external_ref") || undefined,
      locale: form.get("locale") === "en" ? "en" : "fa",
    },
  });
  if (result.response.status === 201 && result.data) {
    const prefix = form.get("return_locale") === "en" ? "/en" : "";
    redirect(`${prefix}/requests/${result.data.id}`);
  }
  return settle(result as never);
}

export async function cancelRequest(form: FormData): Promise<ActionResult> {
  return settle(await call("POST", `/v1/verification-requests/${pathId(form, "id")}/cancel`));
}

export async function remindCandidate(form: FormData): Promise<ActionResult> {
  const check = form.has("check_id") ? pathId(form, "check_id") : null;
  return settle(
    await call("POST", `/v1/verification-requests/${pathId(form, "id")}/remind`, {
      query: check ? { check_id: check } : undefined,
    }),
  );
}

/** The notice before a negative decision: the candidate gets days to explain (spec §3). */
export async function sendNotice(form: FormData): Promise<ActionResult> {
  const id = pathId(form, "id");
  const days = Number(text(form, "response_days") || "7");
  return settle(
    await call("POST", `/v1/verification-requests/${id}/candidate-notices`, {
      headers: idempotency(form),
      body: { check_ids: list(form, "check_ids"), response_days: days, message: text(form, "message") || undefined },
    }),
  );
}

export async function addReader(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/verification-requests/${pathId(form, "id")}/readers`, {
      body: { user_id: text(form, "user_id") },
    }),
  );
}

export async function pinRequestView(form: FormData): Promise<ActionResult> {
  const filters = requestFilters(Object.fromEntries(form), "private");
  return settle(
    await call("POST", "/v1/me/request-views", {
      headers: idempotency(form),
      body: { name: text(form, "name"), filters },
    }),
  );
}

export async function unpinRequestView(form: FormData): Promise<ActionResult> {
  return settle(await call("DELETE", "/v1/me/request-views/" + pathId(form, "view_id")));
}
