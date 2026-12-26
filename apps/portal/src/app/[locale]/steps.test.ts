import { afterEach, beforeEach, expect, it, vi } from "vitest";
import {
  addReferees,
  answerNotice,
  confirmCheckCode,
  confirmConsent,
  confirmRevoke,
  declineInvite,
  fixReferee,
  fulfillWithCredential,
  sendConsentCode,
  sendRevokeCode,
  submitCheck,
} from "@/app/[locale]/c/actions";
import { respondHr, sendHrCode, verifyHrCode } from "@/app/[locale]/e/actions";
import { declineReferee, sendRefereeCode, submitReferee, verifyRefereeCode } from "@/app/[locale]/r/actions";
import { hasSession } from "@/lib/api";
import { SESSION_COOKIE } from "@/lib/constants";
import { confirmedReceipt, readFlow, saveFlow, saveReceipt } from "@/lib/flow";
import { POST as upload } from "@/app/api/uploads/route";

const jar = new Map<string, string>();
const token = "private_example";
const check = "chk_education";
const records: Array<{ url: URL; method: string; headers: Headers; body: unknown }> = [];
const challenge = { challenge_id: "example_challenge", destination_masked: "••••" };
const checked = { step_up_token: "simulated-proof" };
const placeholder = "123456";
const route = "/c/" + token;
const input = route + "/checks/" + check;
let locale = "en";
const request = vi.fn<typeof fetch>();

vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (key: string) => (jar.has(key) ? { value: jar.get(key) } : undefined),
    has: (key: string) => jar.has(key),
    set: (key: string, value: string) => void jar.set(key, value),
    delete: (key: string) => void jar.delete(key),
  }),
}));
vi.mock("next-intl/server", () => ({ getLocale: async () => locale }));
vi.mock("@/i18n/navigation", () => ({
  redirect: ({ href, locale }: { href: string; locale: string }) => {
    throw new Error(locale + ":" + href);
  },
}));
vi.mock("next/navigation", () => ({
  redirect: (href: string) => {
    throw new Error(href);
  },
}));

function form(entries: Record<string, string | File> = {}) {
  const fields = new FormData();
  fields.set("token", token);
  fields.set("check_id", check);
  for (const [name, value] of Object.entries(entries)) fields.set(name, value);
  return fields;
}

function respond(data: unknown, status = 200) {
  request.mockResolvedValueOnce(
    new Response(status === 204 ? null : JSON.stringify(data), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
}
function refuse(status = 422) {
  respond({ status, type: "urn:problem", code: "please-review" }, status);
}
function at(i: number) {
  const row = records.at(i);
  if (!row) throw new Error("Expected request");
  return row;
}
function redirect(action: Promise<unknown>, path: string) {
  return expect(action).rejects.toThrow(new Error(locale + ":" + path));
}
function documentFile() {
  return new File(["synthetic document"], "record.pdf", { type: "application/pdf" });
}

beforeEach(() => {
  locale = "en";
  records.length = 0;
  jar.clear();
  jar.set(SESSION_COOKIE, "local-placeholder");
  request.mockReset();
  vi.stubGlobal("fetch", (url: URL | string, init: RequestInit) => {
    const body = typeof init.body === "string" ? JSON.parse(init.body) : init.body;
    records.push({ url: new URL(url), headers: new Headers(init.headers), method: init.method ?? "GET", body });
    return request(url, init);
  });
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

it.each(["fulfilled", "revoked"] as const)("only shows %s for its own recent, confirmed outcome", async (done) => {
  const now = vi.spyOn(Date, "now").mockReturnValue(1000);
  expect(await confirmedReceipt(token, done)).toBeUndefined();
  await saveFlow({ kind: "receipt", subject: token, data: { done } });
  expect(await confirmedReceipt(token, done)).toBeUndefined();
  await saveReceipt(token, done);
  expect(await confirmedReceipt(token, done)).toBe(done);
  expect(await confirmedReceipt("another_invitation", done)).toBeUndefined();
  expect(await confirmedReceipt(token, "declined")).toBeUndefined();
  expect(await confirmedReceipt(token, "unknown")).toBeUndefined();
  expect(await confirmedReceipt(token)).toBeUndefined();
  now.mockReturnValue(601000);
  expect(await confirmedReceipt(token, done)).toBeUndefined();
});

it("binds a revocation to the original decision, leaves it pending on refusal and clears it on success", async () => {
  const data = form({ consent_id: "consent_first" });
  await redirect(confirmRevoke(data), route + "?error=expired");
  refuse();
  await redirect(sendRevokeCode(data), route + "?error=please-review");
  respond(challenge);
  await redirect(sendRevokeCode(data), route + "?step=revoke");
  expect(at(-1).body).toEqual({ purpose: "consent_revoke", consent_id: "consent_first", lang: "en" });
  data.set("consent_id", "consent_other");
  await redirect(confirmRevoke(data), route + "?step=revoke&error=bad-code");
  data.set("code", placeholder);
  refuse();
  await redirect(confirmRevoke(data), route + "?step=revoke&error=bad-code");
  respond(checked);
  refuse(409);
  await redirect(confirmRevoke(data), route + "?error=please-review");
  expect(await readFlow("revoke", token)).toBeTruthy();
  expect(await readFlow("receipt", token)).toBeNull();
  respond(checked);
  respond({}, 204);
  await redirect(confirmRevoke(data), route + "?done=revoked");
  expect(at(-1).url.pathname).toBe("/v1/consents/consent_first");
  expect(at(-1).method).toBe("DELETE");
  expect(at(-1).headers.get("X-Step-Up-Token")).toBe(checked.step_up_token);
  expect(await readFlow("revoke", token)).toBeNull();
  expect((await readFlow("receipt", token))?.data?.done).toBe("revoked");
  expect(await readFlow("receipt", "another_invitation")).toBeNull();
});

it("preserves a localized consent choice and never shows a receipt on failure", async () => {
  locale = "fa";
  const data = form({ "decision.chk_A": "agree" });
  await redirect(confirmConsent(data), route + "?error=expired");
  refuse();
  await redirect(sendConsentCode(data), route + "?error=please-review");
  respond(challenge);
  await redirect(sendConsentCode(data), route + "?step=code");
  await redirect(confirmConsent(data), route + "?step=code&error=bad-code");
  data.set("code", "۱۲۳۴۵۶");
  refuse();
  await redirect(confirmConsent(data), route + "?step=code&error=bad-code");
  expect(at(-1).body).toEqual({ code: placeholder });
  respond(checked);
  refuse(409);
  await redirect(confirmConsent(data), route + "?error=please-review");
  expect(await readFlow("receipt", token)).toBeNull();
  expect(await readFlow("consent", token)).toBeTruthy();
});

it("offers sign-in at the same localized step and only records a declined invite on success", async () => {
  refuse(401);
  const target = encodeURIComponent("/en" + route);
  await expect(sendConsentCode(form({ "decision.chk_A": "agree" }))).rejects.toThrow(
    "/api/auth/login?returnTo=" + target,
  );
  refuse();
  await redirect(declineInvite(form()), route + "?error=please-review");
  expect(await readFlow("receipt", token)).toBeNull();
  respond({});
  await redirect(declineInvite(form()), route + "?done=declined");
  expect(at(-1).headers.has("Authorization")).toBe(false);
  expect((await readFlow("receipt", token))?.data?.done).toBe("declined");
});

it("keeps the authorized degree and its localized year through confirmation", async () => {
  const fields = form({
    type: "degree",
    university: "North campus",
    field: "Math",
    graduation_year: "۱۴٠۲",
    degree_number: "DEG",
    abroad: "on",
    document: documentFile(),
  });
  respond({ file_id: "file_degree" });
  respond(challenge);
  await redirect(submitCheck(fields), input + "?step=code");
  expect((at(0).body as FormData).get("kind")).toBe("degree");
  expect(at(1).body).toMatchObject({
    purpose: "degree_authorization",
    check_id: check,
    degree: { file_ids: ["file_degree"], university: "North campus", degree_number: "DEG" },
  });
  fields.set("university", "Changed after the request");
  fields.set("code", placeholder);
  refuse();
  await redirect(confirmCheckCode(fields), input + "?step=code&error=bad-code");
  respond(checked);
  refuse();
  await redirect(confirmCheckCode(fields), input + "?error=please-review");
  respond(checked);
  respond({ next: "review" });
  await redirect(confirmCheckCode(fields), input + "?done=review");
  expect(at(-1).body).toEqual({
    degree: {
      university: "North campus",
      field: "Math",
      level: "bachelor",
      graduation_year: 1402,
      degree_number: "DEG",
      abroad: true,
      document_file_ids: ["file_degree"],
    },
  });
  expect(at(-1).headers.has("Idempotency-Key")).toBe(true);
  expect(await readFlow("degree", check)).toBeNull();
});

it.each(["", "130", "1400.2", "1299", "1501"])(
  "rejects the invalid graduation year %s before upload",
  async (value) => {
    await redirect(
      submitCheck(form({ type: "degree", graduation_year: value, document: documentFile() })),
      input + "?error=validation-error",
    );
    expect(records).toHaveLength(0);
  },
);

it("tells apart missing, empty, refused and incomplete degree records", async () => {
  const fields = form({ type: "degree", graduation_year: "1403" });
  await redirect(submitCheck(fields), input + "?error=document-required");
  fields.set("document", new File([], "empty.pdf"));
  await redirect(submitCheck(fields), input + "?error=document-required");
  expect(records).toHaveLength(0);
  fields.set("document", documentFile());
  refuse(413);
  await redirect(submitCheck(fields), input + "?error=upload-failed");
  respond({ file_id: "file_degree" });
  refuse(422);
  await redirect(submitCheck(fields), input + "?error=please-review");
  expect(await readFlow("degree", check)).toBeNull();
});

it("only sends uploaded identifiers, not attachments or implied consent, with the identity form", async () => {
  const fields = form({ type: "identity", card_front: documentFile(), card_back: documentFile() });
  respond({ file_id: "front" });
  respond({ file_id: "back" });
  respond({ next: "verify", challenge });
  await redirect(submitCheck(fields), input + "?step=code");
  expect(at(2).body).toEqual({
    identity: { national_id: "", card_front_file_id: "front", card_back_file_id: "back", accepted_consent: false },
  });
  await redirect(confirmCheckCode(fields), input + "?step=code&error=bad-code");
  fields.set("code", placeholder);
  refuse(429);
  await redirect(confirmCheckCode(fields), input + "?step=code&error=otp-rate-limited");
  refuse();
  await redirect(confirmCheckCode(fields), input + "?step=code&error=bad-code");
  respond({ next: "done" });
  await redirect(confirmCheckCode(fields), input + "?done=done");
  await redirect(confirmCheckCode(fields), input + "?error=expired");
});

it.each([true, false])(
  "normalizes month inputs and includes only the chosen employment method (current %s)",
  async (current) => {
    const base = {
      type: "employment",
      employer: "Cedar",
      title: "Support",
      from_year: "2021",
      from_month: "3",
      to_year: "2022",
      to_month: "9",
      work_email: "person@example.test",
    };
    const data = form(current ? { ...base, current: "on" } : { ...base, method: "document", document: documentFile() });
    if (!current) respond({ file_id: "record" });
    respond({ next: "submitted" });
    await redirect(submitCheck(data), input + "?done=submitted");
    expect(at(-1).body).toEqual({
      employment: {
        employer: "Cedar",
        title: "Support",
        employment_type: "employee",
        current,
        period_from: "2021-03",
        document_file_ids: current ? [] : ["record"],
        ...(current
          ? { method: "work_email", work_email: "person@example.test" }
          : { method: "document", period_to: "2022-09" }),
      },
    });
  },
);

it("requires complete calendar dates, keeps optional expiry absent and identifies a temporary outage", async () => {
  const info = {
    type: "certificate",
    issued_on_year: "2024",
    issued_on_month: "2",
    issued_on_day: "29",
    name: "Safety",
    issuer: "Cedar",
  };
  await redirect(submitCheck(form({ ...info, expires_on_year: "2027" })), input + "?error=validation-error");
  await redirect(submitCheck(form({ ...info, issued_on_day: "30" })), input + "?error=validation-error");
  await redirect(submitCheck(form({ type: "unknown" })), input + "?error=validation-error");
  expect(records).toHaveLength(0);
  request.mockRejectedValueOnce(new Error("Offline"));
  await redirect(submitCheck(form(info)), input + "?error=unreachable");
  respond({ file_id: "cert" });
  respond({ next: "accepted" });
  await redirect(submitCheck(form({ ...info, document: documentFile() })), input + "?done=accepted");
  expect(at(-1).body).toEqual({
    certificate: { name: "Safety", issuer: "Cedar", issued_on: "2024-02-29", document_file_ids: ["cert"] },
  });
});

it("accepts only complete reference rows and reports rejected corrections or notices", async () => {
  const data = form({ request_id: "req_1", name_1: "Alice", contact_1: "a@example.test", name_3: "Incomplete" });
  await redirect(addReferees(data), route + "/references?error=reference-limit");
  data.set("name_2", "Sam");
  data.set("contact_2", "s@example.test");
  refuse();
  await redirect(addReferees(data), route + "/references?error=please-review");
  respond({});
  await redirect(addReferees(data), route + "/references?done=added");
  expect(at(-1).body).toEqual({
    referees: [
      { name: "Alice", relationship: "manager", contact: "a@example.test" },
      { name: "Sam", relationship: "manager", contact: "s@example.test" },
    ],
  });
  data.set("reference_id", "ref_1");
  await redirect(fixReferee(data), route + "/references?error=validation-error");
  data.set("contact", "new@example.test");
  refuse();
  await redirect(fixReferee(data), route + "/references?error=please-review");
  respond({});
  await redirect(fixReferee(data), route + "/references?done=fixed");
  expect(at(-1).method).toBe("PATCH");
  data.set("notice_id", "notice_1");
  await redirect(answerNotice(data), route + "/notices/notice_1?error=validation-error");
  data.set("response", "  Please check again  ");
  refuse();
  await redirect(answerNotice(data), route + "/notices/notice_1?error=please-review");
  respond({});
  await redirect(answerNotice(data), route + "/notices/notice_1?done=sent");
  expect(at(-1).body).toEqual({ response: "Please check again" });
});

it("starts wallet reuse with the invitation and waits for a code, even without JavaScript", async () => {
  const data = form({ credential_id: "cr_saved" });
  refuse();
  await redirect(fulfillWithCredential(data), input + "?error=please-review");
  expect(await readFlow("receipt", token)).toBeNull();
  respond(challenge);
  await redirect(fulfillWithCredential(data), input + "?step=code");
  expect(at(-1).body).toEqual({
    purpose: "share",
    check_id: check,
    credential_id: "cr_saved",
    invite_token: token,
    lang: "en",
  });
  expect((await readFlow("credential", check))?.data).toMatchObject({ token, credential_id: "cr_saved" });
  expect(at(-1).url.pathname).toBe("/v1/step-up/challenges");
  await redirect(
    confirmCheckCode(form({ token: "another_invitation", code: placeholder })),
    "/c/another_invitation/checks/" + check + "?error=expired",
  );
  await redirect(confirmCheckCode(form()), input + "?step=code&error=bad-code");
  refuse();
  await redirect(confirmCheckCode(form({ code: placeholder })), input + "?step=code&error=bad-code");
  expect(await readFlow("receipt", token)).toBeNull();
  respond(checked);
  respond({ check_id: check, status: "fulfilled_by_credential", result: "verified" });
  await redirect(confirmCheckCode(form({ code: "۱۲۳۴۵۶", credential_id: "cr_other" })), route + "?done=fulfilled");
  expect(at(-2).body).toEqual({ code: "123456" });
  expect(at(-1).headers.get("X-Step-Up-Token")).toBe(checked.step_up_token);
  expect(at(-1).body).toEqual({ credential_id: "cr_saved" });
  expect((await readFlow("receipt", token))?.data?.done).toBe("fulfilled");
  expect(await readFlow("receipt", "another_invitation")).toBeNull();
  await redirect(confirmCheckCode(form({ code: placeholder })), input + "?error=expired");
});

it.each([
  { check_id: "other", status: "fulfilled_by_credential", result: "verified" },
  { check_id: check, status: "awaiting_input", result: null },
  { check_id: check, status: "fulfilled_by_credential", result: "unable_to_verify" },
])("does not claim successful reuse for a different or incomplete response", async (result) => {
  respond(challenge);
  await redirect(fulfillWithCredential(form({ credential_id: "cr_saved" })), input + "?step=code");
  respond(checked);
  respond(result);
  await redirect(confirmCheckCode(form({ code: placeholder })), input + "?error=validation-error");
  expect(await readFlow("receipt", token)).toBeNull();
});

it("cannot confirm a stale credential choice", async () => {
  await saveFlow({
    kind: "credential",
    subject: check,
    ...challenge,
    data: { token, credential_id: "cr_saved", expires: Date.now() - 1 },
  });
  await redirect(confirmCheckCode(form({ code: placeholder })), input + "?error=expired");
  expect(records).toHaveLength(0);
});

it.each([
  { type: "hr", prefix: "e", request: sendHrCode, verify: verifyHrCode, finish: respondHr, lang: "fa" },
  {
    type: "referee",
    prefix: "r",
    request: sendRefereeCode,
    verify: verifyRefereeCode,
    finish: submitReferee,
    lang: "en",
  },
])("verifies the $type form before accepting responses and lets the person recover from a delay", async (item) => {
  const path = "/" + item.prefix + "/" + token;
  const fields = form();
  locale = item.lang;
  await redirect(item.verify(fields), path + "?error=expired");
  await redirect(item.finish(fields), path + "?error=expired");
  refuse();
  await redirect(item.request(fields), path + "?error=please-review");
  respond(challenge);
  await redirect(item.request(fields), path + "?step=code");
  expect(at(-1).url.searchParams.get("lang")).toBe(locale);
  expect(at(-1).headers.has("Authorization")).toBe(false);
  await redirect(item.verify(fields), path + "?step=code&error=bad-code");
  fields.set("code", "١۲۳۴۵۶");
  refuse();
  await redirect(item.verify(fields), path + "?step=code&error=bad-code");
  refuse(429);
  await redirect(item.verify(fields), path + "?step=code&error=otp-rate-limited");
  respond(checked);
  await redirect(item.verify(fields), path + "?step=form");
  expect(at(-1).body).toEqual({ challenge_id: challenge.challenge_id, code: placeholder });
  expect(await readFlow(item.type, token)).toMatchObject({ data: { step_up: checked.step_up_token } });
});

it.each(["corrected", "confirmed", "unconfirmed"])(
  "sends the appropriate employment details for %s",
  async (response) => {
    const path = "/e/" + token;
    const entries = {
      response,
      code: placeholder,
      title: "Consultant",
      engagement: "contract",
      from_year: "2020",
      from_month: "2",
    };
    const fields = form(response === "corrected" ? { ...entries, to_year: "2021", to_month: "12" } : entries);
    respond(challenge);
    await redirect(sendHrCode(fields), path + "?step=code");
    respond(checked);
    await redirect(verifyHrCode(fields), path + "?step=form");
    refuse();
    await redirect(respondHr(fields), path + "?step=form&error=please-review");
    respond({});
    await redirect(respondHr(fields), path + "?done=responded");
    expect(at(-1).body).toEqual(
      response === "unconfirmed"
        ? { response }
        : {
            response,
            title: "Consultant",
            engagement: "contract",
            period: response === "confirmed" ? "2020-02.." : "2020-02..2021-12",
          },
    );
    expect(await readFlow("hr", token)).toBeNull();
  },
);

it("a reference draft does not imply consent or summary sharing", async () => {
  const path = "/r/" + token;
  const data = form({
    code: placeholder,
    q_rating: "4",
    kind_rating: "scale",
    q_text: "  5  ",
    q_blank: "  ",
    intent: "draft",
  });
  respond(challenge);
  await redirect(sendRefereeCode(data), path + "?step=code");
  respond(checked);
  await redirect(verifyRefereeCode(data), path + "?step=form");
  refuse();
  await redirect(submitReferee(data), path + "?step=form&error=please-review");
  respond({});
  await redirect(submitReferee(data), path + "?step=form&done=draft");
  expect(at(-1).method).toBe("PUT");
  expect(at(-1).body).toEqual({ answers: { rating: 4, text: "5" } });
  data.set("intent", "submit");
  await redirect(submitReferee(data), path + "?step=form&error=consent-required");
  data.set("consent", "on");
  refuse();
  await redirect(submitReferee(data), path + "?step=form&error=please-review");
  respond({});
  await redirect(submitReferee(data), path + "?done=submitted");
  expect(at(-1).body).toEqual({
    answers: { rating: 4, text: "5" },
    consent: true,
    share_summary_consent: false,
    lang: "en",
  });
  expect(at(-1).headers.has("Authorization")).toBe(false);
  expect(await readFlow("referee", token)).toBeNull();
});

it("allows declining without submitting a reference form", async () => {
  refuse();
  const path = "/r/" + token;
  await redirect(declineReferee(form()), path + "?error=please-review");
  respond({});
  await redirect(declineReferee(form()), path + "?done=declined");
  expect(at(-1).url.pathname).toBe("/v1/reference-invites/" + token + "/decline");
  expect(at(-1).body).toBeUndefined();
});

it("distinguishes signed-out, oversized and interrupted document uploads from a completed upload", async () => {
  function incoming(payload: FormData, length: number) {
    return {
      headers: new Headers({ origin: "http://localhost", host: "localhost", "content-length": String(length) }),
      formData: async () => payload,
    } as Parameters<typeof upload>[0];
  }
  const fields = form({ file: documentFile(), kind: "certificate" });
  expect(await hasSession()).toBe(true);
  jar.clear();
  expect(await hasSession()).toBe(false);
  expect((await upload(incoming(fields, 24))).status).toBe(401);
  jar.set(SESSION_COOKIE, "local-placeholder");
  expect((await upload(incoming(fields, 11 * 1024 * 1024))).status).toBe(413);
  expect((await upload(incoming(form(), 0))).status).toBe(413);
  expect(request).not.toHaveBeenCalled();
  request.mockRejectedValueOnce(new Error("Timeout"));
  expect((await upload(incoming(fields, 24))).status).toBe(504);
  respond({ file_id: "certificate" }, 201);
  const saved = await upload(incoming(fields, 24));
  expect(saved.status).toBe(201);
  expect(saved.headers.get("Cache-Control")).toBe("no-store");
  expect(await saved.json()).toEqual({ file_id: "certificate" });
  expect((at(-1).body as FormData).get("kind")).toBe("certificate");
});
