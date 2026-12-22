"use server";

import type { ActionResult } from "@/lib/action-result";
import { call } from "@/lib/api/raw";
import { settle } from "@/lib/actions";
import { int, pathId, text } from "@/lib/form";

export async function claimTask(form: FormData): Promise<ActionResult> {
  return settle(await call("POST", `/v1/ops/tasks/${pathId(form, "id")}/claim`, { personal: true }));
}

/** Decide a task. A negative result needs a second person to repeat exactly this decision. */
export async function decideTask(form: FormData): Promise<ActionResult> {
  const decision: Record<string, unknown> = { outcome: text(form, "outcome") ?? "" };
  for (const field of ["contact", "domain", "reason_code", "source", "note"]) {
    const value = text(form, field);
    if (value) decision[field] = value;
  }
  if (form.get("source_confirmed") === "on") decision.source_confirmed = true;
  const verified = text(form, "verified");
  if (verified) {
    try {
      decision.verified = JSON.parse(verified);
    } catch {
      return { ok: false, error: { status: 422, title: "verified: JSON", fields: { verified: "JSON" } } };
    }
  }
  return settle(
    await call("POST", `/v1/ops/tasks/${pathId(form, "id")}/decisions`, {
      personal: true,
      body: { decision, reason: text(form, "reason") ?? "" },
    }),
  );
}

export async function decideDispute(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", `/v1/ops/disputes/${pathId(form, "id")}/decisions`, {
      personal: true,
      body: {
        outcome: text(form, "outcome") ?? "rejected",
        note: text(form, "note"),
        reason: text(form, "reason") ?? "",
      },
    }),
  );
}

export async function patchProvider(form: FormData): Promise<ActionResult> {
  const status = text(form, "status");
  return settle(
    await call("PATCH", `/v1/ops/providers/${pathId(form, "id")}`, {
      personal: true,
      body: { priority: int(form, "priority"), ...(status ? { status } : {}) },
    }),
  );
}
