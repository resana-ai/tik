"use server";

import { getLocale } from "next-intl/server";
import { call, slug } from "@/lib/api";
import { clearFlow, readFlow, saveFlow } from "@/lib/flow";
import { decimalDigits, text } from "@/lib/form";
import { go, safeId } from "@/lib/nav";

interface Challenge {
  challenge_id: string;
  destination_masked: string;
}

async function lang(): Promise<"fa" | "en"> {
  return (await getLocale()) === "en" ? "en" : "fa";
}

export async function sendHrCode(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/e/${token}`;
  const answer = await call<Challenge>("POST", `/v1/employment-confirmations/${token}/otp`, {
    anonymous: true,
    query: { lang: await lang() },
  });
  if (!answer.ok || !answer.data) return go(path, { error: slug(answer) });
  await saveFlow({
    kind: "hr-otp",
    subject: token,
    challenge_id: answer.data.challenge_id,
    destination_masked: answer.data.destination_masked,
  });
  return go(path, { step: "code" });
}

export async function verifyHrCode(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/e/${token}`;
  const flow = await readFlow("hr-otp", token);
  const code = decimalDigits(text(form, "code") ?? "");
  if (!flow?.challenge_id) return go(path, { error: "expired" });
  if (!code) return go(path, { step: "code", error: "bad-code" });
  const answer = await call<{ step_up_token: string }>("POST", `/v1/employment-confirmations/${token}/otp/verify`, {
    anonymous: true,
    body: { challenge_id: flow.challenge_id, code },
  });
  if (!answer.ok || !answer.data)
    return go(path, { step: "code", error: answer.status === 429 ? "otp-rate-limited" : "bad-code" });
  await saveFlow({ kind: "hr", subject: token, data: { step_up: answer.data.step_up_token } });
  return go(path, { step: "form" });
}

function period(form: FormData, name: string): string | undefined {
  const year = text(form, `${name}_year`);
  const month = text(form, `${name}_month`);
  return year && month ? `${year}-${month.padStart(2, "0")}` : undefined;
}

export async function respondHr(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/e/${token}`;
  const flow = await readFlow("hr", token);
  const stepUp = flow?.data?.step_up as string | undefined;
  if (!stepUp) return go(path, { error: "expired" });
  const response = text(form, "response") ?? "";
  const from = period(form, "from");
  const to = period(form, "to");
  const body: Record<string, unknown> = { response };
  if (response === "confirmed" || response === "corrected") {
    body.title = text(form, "title");
    body.engagement = text(form, "engagement");
    if (from) body.period = `${from}..${to ?? ""}`;
  }
  const answer = await call("POST", `/v1/employment-confirmations/${token}`, { anonymous: true, stepUp, body });
  if (!answer.ok) return go(path, { step: "form", error: slug(answer) });
  await clearFlow();
  return go(path, { done: "responded" });
}
