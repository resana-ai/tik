"use server";

import { randomUUID } from "node:crypto";
import { getLocale } from "next-intl/server";
import { call, slug, type Answer } from "@/lib/api";
import { chosenDate } from "@/lib/dates";
import { clearFlow, readFlow, saveFlow, saveReceipt } from "@/lib/flow";
import { decimalDigits, text } from "@/lib/form";
import { decisionScope } from "@/lib/decision";
import { go, safeId, signIn } from "@/lib/nav";

interface Challenge {
  challenge_id: string;
  destination_masked: string;
}

const key = () => ({ "Idempotency-Key": randomUUID() });

async function lang(): Promise<"fa" | "en"> {
  return (await getLocale()) === "en" ? "en" : "fa";
}

function unauthenticated(answer: Answer<unknown>, path: string): Promise<never> | null {
  return answer.status === 401 ? signIn(path) : null;
}

/** Bind the code to both decisions. Checks left for later do not change. */
export async function sendConsentCode(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/c/${token}`;
  const scope = decisionScope(form);
  const language = await lang();
  if (!scope.check_ids.length && !scope.decline_check_ids.length) return go(path, { error: "nothing-chosen" });
  const answer = await call<Challenge>("POST", "/v1/step-up/challenges", {
    body: { purpose: "consent", invite_token: token, ...scope, lang: language },
  });
  await unauthenticated(answer, path);
  if (!answer.ok || !answer.data) return go(path, { error: slug(answer) });
  await saveFlow({
    kind: "consent",
    subject: token,
    challenge_id: answer.data.challenge_id,
    destination_masked: answer.data.destination_masked,
    data: { ...scope, lang: language },
  });
  return go(path, { step: "code" });
}

export async function confirmConsent(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/c/${token}`;
  const flow = await readFlow("consent", token);
  const code = decimalDigits(text(form, "code") ?? "");
  if (!flow?.challenge_id || !flow.data) return go(path, { error: "expired" });
  if (!code) return go(path, { step: "code", error: "bad-code" });
  const proof = await call<{ step_up_token: string }>("POST", `/v1/step-up/challenges/${flow.challenge_id}/verify`, {
    body: { code },
  });
  await unauthenticated(proof, path);
  if (!proof.ok || !proof.data) return go(path, { step: "code", error: "bad-code" });
  const declining = Array.isArray(flow.data.check_ids) && flow.data.check_ids.length === 0;
  const consent = await call("POST", declining ? "/v1/consents/declines" : "/v1/consents", {
    stepUp: proof.data.step_up_token,
    headers: key(),
    body: {
      invite_token: token,
      decline_check_ids: flow.data.decline_check_ids,
      ...(declining ? {} : { check_ids: flow.data.check_ids, lang: flow.data.lang }),
    },
  });
  if (!consent.ok) return go(path, { error: slug(consent) });
  const done = declining ? "declineSelected" : "consent";
  await saveReceipt(token, done);
  return go(path, { done });
}

export async function declineInvite(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/c/${token}`;
  const answer = await call("POST", `/v1/candidate-invites/${token}/decline`, { anonymous: true });
  if (!answer.ok) return go(path, { error: slug(answer) });
  await saveReceipt(token, "declined");
  return go(path, { done: "declined" });
}

export async function sendRevokeCode(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const consentId = safeId(form.get("consent_id"));
  const path = `/c/${token}`;
  const answer = await call<Challenge>("POST", "/v1/step-up/challenges", {
    body: { purpose: "consent_revoke", consent_id: consentId, lang: await lang() },
  });
  await unauthenticated(answer, path);
  if (!answer.ok || !answer.data) return go(path, { error: slug(answer) });
  await saveFlow({
    kind: "revoke",
    subject: token,
    challenge_id: answer.data.challenge_id,
    destination_masked: answer.data.destination_masked,
    data: { consent_id: consentId },
  });
  return go(path, { step: "revoke" });
}

export async function confirmRevoke(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/c/${token}`;
  const flow = await readFlow("revoke", token);
  const code = decimalDigits(text(form, "code") ?? "");
  if (!flow?.challenge_id || !flow.data) return go(path, { error: "expired" });
  if (!code) return go(path, { step: "revoke", error: "bad-code" });
  const proof = await call<{ step_up_token: string }>("POST", `/v1/step-up/challenges/${flow.challenge_id}/verify`, {
    body: { code },
  });
  if (!proof.ok || !proof.data) return go(path, { step: "revoke", error: "bad-code" });
  const done = await call("DELETE", `/v1/consents/${String(flow.data.consent_id)}`, {
    stepUp: proof.data.step_up_token,
  });
  if (!done.ok) return go(path, { error: slug(done) });
  await saveReceipt(token, "revoked");
  return go(path, { done: "revoked" });
}

/** A photo or a document goes straight to the API's upload (scanned, encrypted, deleted on a timer); only its id is kept. */
async function upload(form: FormData, name: string, kind: string): Promise<string | undefined> {
  const file = form.get(name);
  if (!(file instanceof File) || file.size === 0) return undefined;
  const body = new FormData();
  body.set("file", file, file.name);
  body.set("kind", kind);
  const answer = await call<{ file_id: string }>("POST", "/v1/uploads", { body });
  if (!answer.ok || !answer.data) throw new UploadFailed(slug(answer));
  return answer.data.file_id;
}

class UploadFailed extends Error {}

function period(form: FormData, name: string): string | undefined {
  const year = text(form, `${name}_year`);
  const month = text(form, `${name}_month`);
  return year && month ? `${decimalDigits(year)}-${decimalDigits(month).padStart(2, "0")}` : undefined;
}

/** Details of one check. What the API answers decides the next step: a code to confirm, or nothing more to do. */
export async function submitCheck(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const checkId = safeId(form.get("check_id"));
  const type = text(form, "type") ?? "";
  const path = `/c/${token}/checks/${checkId}`;
  let body: Record<string, unknown>;
  try {
    if (type === "identity") {
      const front = await upload(form, "card_front", "national_card");
      const back = await upload(form, "card_back", "national_card");
      body = {
        identity: {
          national_id: text(form, "national_id") ?? "",
          mobile: text(form, "mobile"),
          name_en: text(form, "name_en"),
          card_front_file_id: front,
          card_back_file_id: back,
          accepted_consent: false,
        },
      };
    } else if (type === "degree") {
      // Validate the same Jalali range as DegreeInputs before transferring the document.
      const year = decimalDigits(text(form, "graduation_year") ?? "");
      if (!/^\d{4}$/.test(year) || Number(year) < 1300 || Number(year) > 1500) {
        return go(path, { error: "validation-error" });
      }
      const doc = await upload(form, "document", "degree");
      if (!doc) return go(path, { error: "document-required" });
      const degree = {
        university: text(form, "university") ?? "",
        level: text(form, "level") ?? "bachelor",
        field: text(form, "field") ?? "",
        graduation_year: Number(year),
        degree_number: text(form, "degree_number"),
        document_file_ids: [doc],
        abroad: form.get("abroad") === "on",
      };
      const challenge = await call<Challenge>("POST", "/v1/step-up/challenges", {
        body: {
          purpose: "degree_authorization",
          check_id: checkId,
          lang: await lang(),
          degree: { file_ids: [doc], university: degree.university, degree_number: degree.degree_number },
        },
      });
      await unauthenticated(challenge, path);
      if (!challenge.ok || !challenge.data) return go(path, { error: slug(challenge) });
      await saveFlow({
        kind: "degree",
        subject: checkId,
        challenge_id: challenge.data.challenge_id,
        destination_masked: challenge.data.destination_masked,
        data: { degree },
      });
      return go(path, { step: "code" });
    } else if (type === "employment") {
      const method = text(form, "method") ?? "work_email";
      const doc = await upload(form, "document", "employment");
      const current = form.get("current") === "on";
      body = {
        employment: {
          employer: text(form, "employer") ?? "",
          title: text(form, "title") ?? "",
          period_from: period(form, "from") ?? "",
          period_to: current ? undefined : period(form, "to"),
          current,
          employment_type: text(form, "employment_type") ?? "employee",
          method,
          work_email: method === "work_email" ? text(form, "work_email") : undefined,
          hr_contact: text(form, "hr_contact"),
          document_file_ids: doc ? [doc] : [],
        },
      };
    } else if (type === "certificate") {
      // a day the month does not have, or half a date, must not pass as "no date"
      if (
        ["issued_on", "expires_on"].some(
          (d) => ["day", "month", "year"].some((part) => text(form, `${d}_${part}`)) && !chosenDate(form, d),
        )
      )
        return go(path, { error: "validation-error" });
      const doc = await upload(form, "document", "certificate");
      body = {
        certificate: {
          name: text(form, "name") ?? "",
          issuer: text(form, "issuer") ?? "",
          issued_on: chosenDate(form, "issued_on") ?? "",
          expires_on: chosenDate(form, "expires_on"),
          verification_ref: text(form, "verification_ref"),
          document_file_ids: doc ? [doc] : [],
        },
      };
    } else {
      return go(path, { error: "validation-error" });
    }
  } catch (error) {
    if (error instanceof UploadFailed) return go(path, { error: "upload-failed" });
    throw error;
  }
  const answer = await call<{ next: string; challenge?: Challenge }>("POST", `/v1/checks/${checkId}/inputs`, {
    body,
    headers: key(),
  });
  await unauthenticated(answer, path);
  if (!answer.ok || !answer.data) return go(path, { error: slug(answer) });
  if (answer.data.challenge) {
    await saveFlow({
      kind: "otp",
      subject: checkId,
      challenge_id: answer.data.challenge.challenge_id,
      destination_masked: answer.data.challenge.destination_masked,
    });
    return go(path, { step: "code" });
  }
  return go(path, { done: answer.data.next });
}

export async function confirmCheckCode(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const checkId = safeId(form.get("check_id"));
  const path = `/c/${token}/checks/${checkId}`;
  const code = decimalDigits(text(form, "code") ?? "");
  const flow =
    (await readFlow("otp", checkId)) ?? (await readFlow("degree", checkId)) ?? (await readFlow("credential", checkId));
  if (!flow?.challenge_id) return go(path, { error: "expired" });
  if (!code) return go(path, { step: "code", error: "bad-code" });
  if (flow.kind === "credential") {
    const selection = flow.data;
    if (selection?.token !== token || typeof selection.credential_id !== "string")
      return go(path, { error: "expired" });
    const proof = await call<{ step_up_token: string }>("POST", `/v1/step-up/challenges/${flow.challenge_id}/verify`, {
      body: { code },
    });
    await unauthenticated(proof, path);
    if (!proof.ok || !proof.data?.step_up_token)
      return go(path, { step: "code", error: proof.status === 429 ? "otp-rate-limited" : "bad-code" });
    const result = await call<{ check_id: string; status: string; result: string }>(
      "POST",
      `/v1/checks/${checkId}/fulfill-with-credential`,
      {
        body: { credential_id: selection.credential_id },
        stepUp: proof.data.step_up_token,
        headers: key(),
      },
    );
    await clearFlow();
    await unauthenticated(result, path);
    if (!result.ok) return go(path, { error: slug(result) });
    if (
      result.data?.check_id !== checkId ||
      result.data.status !== "fulfilled_by_credential" ||
      result.data.result !== "verified"
    )
      return go(path, { error: "validation-error" });
    await saveReceipt(token, "fulfilled");
    return go(`/c/${token}`, { done: "fulfilled" });
  }
  if (flow.kind === "degree") {
    const proof = await call<{ step_up_token: string }>("POST", `/v1/step-up/challenges/${flow.challenge_id}/verify`, {
      body: { code },
    });
    if (!proof.ok || !proof.data) return go(path, { step: "code", error: "bad-code" });
    const answer = await call<{ next: string }>("POST", `/v1/checks/${checkId}/inputs`, {
      body: { degree: flow.data?.degree },
      stepUp: proof.data.step_up_token,
      headers: key(),
    });
    if (!answer.ok || !answer.data) return go(path, { error: slug(answer) });
    await clearFlow();
    return go(path, { done: answer.data.next });
  }
  const answer = await call<{ next: string }>("POST", `/v1/checks/${checkId}/otp/confirm`, {
    body: { challenge_id: flow.challenge_id, code },
  });
  if (!answer.ok || !answer.data)
    return go(path, { step: "code", error: answer.status === 429 ? "otp-rate-limited" : "bad-code" });
  await clearFlow();
  return go(path, { done: answer.data.next });
}

export async function fulfillWithCredential(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const checkId = safeId(form.get("check_id"));
  const path = `/c/${token}/checks/${checkId}`;
  const credentialId = safeId(form.get("credential_id"));
  const answer = await call<Challenge>("POST", "/v1/step-up/challenges", {
    body: { purpose: "share", credential_id: credentialId, check_id: checkId, invite_token: token, lang: await lang() },
  });
  await unauthenticated(answer, path);
  if (!answer.ok || !answer.data?.challenge_id) return go(path, { error: slug(answer) });
  await saveFlow({
    kind: "credential",
    subject: checkId,
    challenge_id: answer.data.challenge_id,
    destination_masked: answer.data.destination_masked,
    data: { token, credential_id: credentialId, expires: Date.now() + 600000 },
  });
  return go(path, { step: "code" });
}

export async function addReferees(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const requestId = safeId(form.get("request_id"));
  const path = `/c/${token}/references`;
  const referees = [1, 2, 3, 4, 5]
    .map((n) => ({
      name: text(form, `name_${n}`),
      relationship: text(form, `relationship_${n}`) ?? "manager",
      company: text(form, `company_${n}`),
      contact: text(form, `contact_${n}`),
    }))
    .filter((r) => r.name && r.contact);
  if (referees.length < 2) return go(path, { error: "reference-limit" });
  const answer = await call("POST", `/v1/verification-requests/${requestId}/references`, {
    body: { referees },
    headers: key(),
  });
  await unauthenticated(answer, path);
  if (!answer.ok) return go(path, { error: slug(answer) });
  return go(path, { done: "added" });
}

export async function fixReferee(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const path = `/c/${token}/references`;
  const contact = text(form, "contact");
  if (!contact) return go(path, { error: "validation-error" });
  const answer = await call("PATCH", `/v1/references/${safeId(form.get("reference_id"))}`, { body: { contact } });
  await unauthenticated(answer, path);
  if (!answer.ok) return go(path, { error: slug(answer) });
  return go(path, { done: "fixed" });
}

export async function answerNotice(form: FormData) {
  const token = safeId(form.get("token"), 10);
  const noticeId = safeId(form.get("notice_id"));
  const path = `/c/${token}/notices/${noticeId}`;
  const response = text(form, "response");
  if (!response || response.length < 3) return go(path, { error: "validation-error" });
  const answer = await call("POST", `/v1/candidate-notices/${noticeId}/responses`, {
    body: { response },
    headers: key(),
  });
  await unauthenticated(answer, path);
  if (!answer.ok) return go(path, { error: slug(answer) });
  return go(path, { done: "sent" });
}
