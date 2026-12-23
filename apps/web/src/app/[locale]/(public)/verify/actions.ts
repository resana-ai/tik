"use server";

import { call } from "@/lib/api/raw";

export interface VerifyResult {
  ok?: boolean;
  signature?: { valid: boolean; reason?: string; kid?: string };
  issuer?: { did?: string; trusted?: boolean } | null;
  expiry?: { valid: boolean; expires_at?: unknown } | null;
  status?: Record<string, string> | null;
  type?: string;
  assurance_level?: string;
  environment?: string;
  disclosed_claims?: Record<string, unknown>;
}

/** Check a pasted credential (an SD-JWT, or a W3C credential as JSON) against the issuer's keys and status lists. */
export async function verifyCredential(input: string): Promise<{ result?: VerifyResult; error?: string }> {
  const text = input.trim();
  if (!text || text.length > 60_000) return { error: "empty" };
  let body: Record<string, unknown>;
  if (text.startsWith("{")) {
    try {
      body = { vc: JSON.parse(text) };
    } catch {
      return { error: "json" };
    }
  } else body = { sd_jwt: text };
  const response = await call<VerifyResult>("POST", "/v1/credentials/verify", { anonymous: true, body });
  if (!response.response.ok || !response.data) return { error: "failed" };
  return { result: response.data };
}
