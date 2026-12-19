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

export async function sendRefereeCode(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/r/${token}`;
  const answer = await call<Challenge>("POST", `/v1/reference-invites/${token}/otp`, {
    anonymous: true,
    query: { lang: await lang() },
  });
  if (!answer.ok || !answer.data) return go(path, { error: slug(answer) });
  await saveFlow({
    kind: "referee-otp",
    subject: token,
    challenge_id: answer.data.challenge_id,
    destination_masked: answer.data.destination_masked,
  });
  return go(path, { step: "code" });
}

export async function verifyRefereeCode(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/r/${token}`;
  const flow = await readFlow("referee-otp", token);
  const code = decimalDigits(text(form, "code") ?? "");
  if (!flow?.challenge_id) return go(path, { error: "expired" });
  if (!code) return go(path, { step: "code", error: "bad-code" });
  const answer = await call<{ step_up_token: string }>("POST", `/v1/reference-invites/${token}/otp/verify`, {
    anonymous: true,
    body: { challenge_id: flow.challenge_id, code },
  });
  if (!answer.ok || !answer.data)
    return go(path, { step: "code", error: answer.status === 429 ? "otp-rate-limited" : "bad-code" });
  await saveFlow({ kind: "referee", subject: token, data: { step_up: answer.data.step_up_token } });
  return go(path, { step: "form" });
}

function answersOf(form: FormData): Record<string, unknown> {
  const answers: Record<string, unknown> = {};
  for (const [name, value] of form.entries()) {
    if (!name.startsWith("q_") || typeof value !== "string" || value.trim() === "") continue;
    const id = name.slice(2);
    answers[id] = /^[1-5]$/.test(value) && form.get(`kind_${id}`) === "scale" ? Number(value) : value.trim();
  }
  return answers;
}

export async function submitReferee(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/r/${token}`;
  const flow = await readFlow("referee", token);
  const stepUp = flow?.data?.step_up as string | undefined;
  if (!stepUp) return go(path, { error: "expired" });
  const answers = answersOf(form);
  if (form.get("intent") === "draft") {
    const saved = await call("PUT", `/v1/reference-invites/${token}/draft`, {
      anonymous: true,
      stepUp,
      body: { answers },
    });
    if (!saved.ok) return go(path, { step: "form", error: slug(saved) });
    return go(path, { step: "form", done: "draft" });
  }
  if (form.get("consent") !== "on") return go(path, { step: "form", error: "consent-required" });
  const answer = await call("POST", `/v1/reference-invites/${token}/responses`, {
    anonymous: true,
    stepUp,
    body: {
      answers,
      consent: true,
      share_summary_consent: form.get("share_summary_consent") === "on",
      device_id: text(form, "device_id"),
      lang: await lang(),
    },
  });
  if (!answer.ok) return go(path, { step: "form", error: slug(answer) });
  await clearFlow();
  return go(path, { done: "submitted" });
}

export async function declineReferee(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/r/${token}`;
  const answer = await call("POST", `/v1/reference-invites/${token}/decline`, { anonymous: true });
  if (!answer.ok) return go(path, { error: slug(answer) });
  await clearFlow();
  return go(path, { done: "declined" });
}
