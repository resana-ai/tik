"use server";

import { getTranslations } from "next-intl/server";
import type { ActionResult } from "@/lib/action-result";
import { api } from "@/lib/api/client";
import { call } from "@/lib/api/raw";
import { idempotency, settle } from "@/lib/actions";
import { flag, int, list, pathId, text } from "@/lib/form";
import { ifMatch } from "@/lib/api/server";

export async function saveSettings(form: FormData): Promise<ActionResult> {
  const version = int(form, "version") ?? 0;
  const channels = list(form, "invite_channels") as ("sms" | "email" | "telegram" | "bale")[];
  if (!channels.length) {
    const t = await getTranslations("settings");
    const title = t("channelRequired");
    return { ok: false, error: { status: 422, title, fields: { invite_channels: title } } };
  }
  return settle(
    await (
      await api()
    ).PATCH("/v1/org/settings", {
      headers: ifMatch(version),
      body: {
        default_package_id: text(form, "default_package_id") ?? null,
        reference_retention_months: int(form, "reference_retention_months"),
        require_manager_reference: flag(form, "require_manager_reference"),
        candidate_notice_days: int(form, "candidate_notice_days"),
        report_access: (text(form, "report_access") ?? "requester_and_admins") as "team",
        invite_channels: channels,
        invite_expiry_days: int(form, "invite_expiry_days"),
        billing_mode: (text(form, "billing_mode") ?? "prepaid") as "prepaid",
        test_mode: flag(form, "test_mode"),
      },
    }),
  );
}

export async function createWebhook(form: FormData): Promise<ActionResult> {
  return settle(
    await call("POST", "/v1/org/webhooks", {
      headers: idempotency(form),
      body: { url: text(form, "url") ?? "", events: list(form, "events") },
    }),
  );
}

export async function deleteWebhook(form: FormData): Promise<ActionResult> {
  return settle(await call("DELETE", `/v1/org/webhooks/${pathId(form, "id")}`));
}

export async function testWebhook(form: FormData): Promise<ActionResult> {
  return settle(await call("POST", `/v1/org/webhooks/${pathId(form, "id")}/test`), undefined);
}
