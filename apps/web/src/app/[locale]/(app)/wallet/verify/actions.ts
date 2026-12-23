"use server";

import type { ActionResult } from "@/lib/action-result";
import { call } from "@/lib/api/raw";
import { settle } from "@/lib/actions";

export interface CheckState {
  id: string;
  type?: string;
  status: string;
  result?: string | null;
  assurance_level?: string | null;
  environment?: string;
  explanation?: { fa: string; en: string } | null;
  reason_code?: string | null;
  fallback_offered?: boolean;
  next?: string;
  challenge?: { challenge_id: string; destination_masked: string; expires_at: string } | null;
}

const ID = /^[A-Za-z0-9_-]{1,80}$/;
const bad = (): ActionResult<never> => ({ ok: false, error: { status: 422, title: "invalid" } });

export async function startIdentity(body: {
  national_id: string;
  mobile?: string;
  name_en?: string;
  accepted_consent: boolean;
  lang: "fa" | "en";
}): Promise<ActionResult<CheckState>> {
  return settle(
    await call<CheckState>("POST", "/v1/identity-checks", {
      personal: true,
      body,
      headers: { "Idempotency-Key": crypto.randomUUID() },
    }),
  );
}

export async function confirmIdentityOtp(
  checkId: string,
  challengeId: string,
  code: string,
): Promise<ActionResult<{ status: string; next: string }>> {
  if (!ID.test(checkId)) return bad();
  return settle(
    await call("POST", `/v1/identity-checks/${checkId}/otp/confirm`, {
      personal: true,
      body: { challenge_id: challengeId, code },
    }),
  );
}

export async function identityStatus(checkId: string): Promise<ActionResult<CheckState>> {
  if (!ID.test(checkId)) return bad();
  return settle(await call<CheckState>("GET", `/v1/identity-checks/${checkId}`, { personal: true }));
}

export async function identityFallback(
  checkId: string,
  body: {
    national_id: string;
    name_en?: string;
    card_front_file_id: string;
    card_back_file_id?: string;
    accepted_consent: boolean;
    lang: "fa" | "en";
  },
): Promise<ActionResult<CheckState>> {
  if (!ID.test(checkId)) return bad();
  return settle(await call<CheckState>("POST", `/v1/identity-checks/${checkId}/fallback`, { personal: true, body }));
}

export async function startSelfCheck(body: Record<string, unknown>, token: string): Promise<ActionResult<CheckState>> {
  return settle(
    await call<CheckState>("POST", "/v1/self-checks", {
      personal: true,
      body,
      headers: { "X-Step-Up-Token": token, "Idempotency-Key": crypto.randomUUID() },
    }),
  );
}

export async function confirmCheckOtp(
  checkId: string,
  challengeId: string,
  code: string,
): Promise<ActionResult<{ status: string; next: string }>> {
  if (!ID.test(checkId)) return bad();
  return settle(
    await call("POST", `/v1/checks/${checkId}/otp/confirm`, {
      personal: true,
      body: { challenge_id: challengeId, code },
    }),
  );
}

export async function selfCheckStatus(checkId: string): Promise<ActionResult<CheckState>> {
  if (!ID.test(checkId)) return bad();
  return settle(await call<CheckState>("GET", `/v1/self-checks/${checkId}`, { personal: true }));
}

export async function universities(q: string): Promise<{ id?: string; name_fa: string; name_en?: string }[]> {
  const result = await call<{ items: { id?: string; name_fa: string; name_en?: string }[] }>(
    "GET",
    "/v1/universities",
    { personal: true, query: { q, limit: 8 } },
  );
  return result.data?.items ?? [];
}
