"use server";

import type { ActionResult } from "@/lib/action-result";
import { call } from "@/lib/api/raw";
import { idempotency, settle } from "@/lib/actions";
import { list, pathId, text } from "@/lib/form";

const ID = /^[A-Za-z0-9_-]{1,80}$/;

/** Withdraw a consent: running checks stop at once and the employer's access ends (spec §3). */
export async function revokeConsent(id: string, token: string): Promise<ActionResult> {
  if (!ID.test(id)) return { ok: false, error: { status: 422, title: "invalid" } };
  return settle(await call("DELETE", `/v1/consents/${id}`, { personal: true, headers: { "X-Step-Up-Token": token } }));
}

export async function addToWallet(form: FormData): Promise<ActionResult> {
  return settle(await call("POST", `/v1/checks/${pathId(form, "check_id")}/add-to-wallet`, { personal: true }));
}

export async function respondNotice(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/candidate-notices/${pathId(form, "notice_id")}/responses`, {
      personal: true,
      body: { response: text(form, "response") ?? "" },
      headers: idempotency(form),
    }),
  );
}

export async function openDispute(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", "/v1/disputes", {
      personal: true,
      body: {
        check_id: pathId(form, "check_id"),
        reason: text(form, "reason") ?? "",
        evidence_file_ids: list(form, "evidence").filter(Boolean),
      },
      headers: idempotency(form),
    }),
  );
}
