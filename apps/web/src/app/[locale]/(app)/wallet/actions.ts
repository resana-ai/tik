"use server";

import { redirect } from "next/navigation";
import { getLocale } from "next-intl/server";
import type { ActionResult } from "@/lib/action-result";
import { call, callFile } from "@/lib/api/raw";
import { idempotency, settle } from "@/lib/actions";
import { flag, pathId } from "@/lib/form";

export async function deleteCredential(form: FormData): Promise<ActionResult> {
  const result = await call("DELETE", `/v1/me/credentials/${pathId(form, "id")}`, { personal: true });
  if (result.response.status === 204) redirect((await getLocale()) === "en" ? "/en/wallet" : "/wallet");
  return settle(result);
}

export async function setVisibility(id: string, visibility: boolean): Promise<ActionResult> {
  if (!/^[A-Za-z0-9_-]{1,80}$/.test(id)) return { ok: false, error: { status: 422, title: "invalid" } };
  return settle(await call("PATCH", `/v1/me/credentials/${id}`, { personal: true, body: { visibility } }));
}

/** The credential for an outside wallet; the code is bound to this credential (spec §6). */
export async function exportCredential(
  id: string,
  token: string,
  format: "sd_jwt" | "ldp_vc",
): Promise<ActionResult<{ body: string; filename: string; type: string }>> {
  if (!/^[A-Za-z0-9_-]{1,80}$/.test(id)) return { ok: false, error: { status: 422, title: "invalid" } };
  const file = await callFile(`/v1/me/credentials/${id}/export?format=${format}`, {
    headers: { "X-Step-Up-Token": token },
  });
  if (!file.ok) {
    const problem = (file.problem ?? {}) as { title?: string; detail?: string };
    return {
      ok: false,
      error: { status: file.status, title: problem.title ?? "export failed", detail: problem.detail },
    };
  }
  return {
    ok: true,
    data: {
      body: new TextDecoder().decode(file.body),
      filename: `${id}.${format === "sd_jwt" ? "sd-jwt" : "json"}`,
      type: file.type,
    },
  };
}

export async function confirmShareAction(id: string, token: string): Promise<ActionResult> {
  if (!/^[A-Za-z0-9_-]{1,80}$/.test(id)) return { ok: false, error: { status: 422, title: "invalid" } };
  return settle(
    await call("POST", `/v1/shares/${id}/confirm`, { personal: true, headers: { "X-Step-Up-Token": token } }),
  );
}

export async function revokeShare(form: FormData): Promise<ActionResult> {
  return settle(await call("DELETE", `/v1/shares/${pathId(form, "id")}`, { personal: true }));
}

export async function createShare(
  body: {
    credential_ids: string[];
    disclosed_fields: Record<string, string[]>;
    audience: { type: "link" | "org"; org_id?: string };
    expires_in_days: number;
  },
  token: string,
  idem: string,
): Promise<ActionResult<{ id: string; url: string }>> {
  const result = await call<{ id: string; url: string }>("POST", "/v1/shares", {
    personal: true,
    body,
    headers: { "X-Step-Up-Token": token, "Idempotency-Key": idem },
  });
  if (result.response.status === 201 && result.data) {
    const prefix = (await getLocale()) === "en" ? "/en" : "";
    redirect(`${prefix}/wallet/shares/${result.data.id}`);
  }
  return settle(result);
}

export async function saveMySettings(form: FormData): Promise<ActionResult> {
  return settle(
    await call("PATCH", "/v1/me/settings", {
      personal: true,
      body: {
        default_share_expiry_days: Number(form.get("default_share_expiry_days") ?? 30),
        language: form.get("language") === "en" ? "en" : "fa",
        notify: { email: flag(form, "notify_email") },
      },
      headers: idempotency(form),
    }),
  );
}
