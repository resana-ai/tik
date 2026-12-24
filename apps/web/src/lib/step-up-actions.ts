"use server";

import { redirect } from "next/navigation";
import type { ActionResult } from "./action-result";
import { call } from "./api/raw";
import { settle } from "./actions";

export interface Challenge {
  challenge_id: string;
  destination_masked: string;
  expires_at: string;
}

/** Ask Core to send a one-time code bound to exactly this action (the API computes the binding). */
export async function startStepUp(payload: Record<string, unknown>): Promise<ActionResult<Challenge>> {
  const result = await call<Challenge>("POST", "/v1/step-up/challenges", { personal: true, body: payload });
  if (result.response.status === 401) redirect("/api/auth/refresh");
  if (result.response.ok) return { ok: true, data: result.data };
  return settle(result);
}

/** Check the code; the token it returns proves this one action and expires within minutes. */
export async function verifyStepUp(
  challengeId: string,
  code: string,
): Promise<ActionResult<{ step_up_token: string }>> {
  if (!/^[A-Za-z0-9_-]{1,80}$/.test(challengeId)) return { ok: false, error: { status: 422, title: "invalid" } };
  const result = await call<{ step_up_token: string }>("POST", `/v1/step-up/challenges/${challengeId}/verify`, {
    personal: true,
    body: { code },
  });
  if (result.response.ok) return { ok: true, data: result.data };
  return settle(result);
}
