import { act, fireEvent, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { toast } from "@resana/ui/toast";
import { renderUI, MESSAGES, translator } from "@/test/intl";
import { StepUp } from "@/components/step-up";
import { UploadField } from "@/components/upload-field";
import { SelfCheckWizard } from "./verify/[type]/self-check-wizard";
import { IdentityWizard } from "./verify/identity/identity-wizard";
import { CheckProgress } from "./verify/check-progress";
import { ShareBuilder } from "./shares/new/share-builder";
import { ConfirmShare } from "./shares/[id]/confirm-share";
import { ExportButton } from "./credentials/[id]/export-button";
import { VisibilitySwitch } from "./credentials/[id]/visibility-switch";
import { RevokeConsent } from "../me/requests/revoke-consent";

vi.mock("next/headers", () => ({
  cookies: async () =>
    new Map([
      ["tik_session", { value: "synthetic" }],
      ["tik_org", { value: "org_workspace" }],
    ]),
}));
vi.mock("next-intl/server", () => ({
  getTranslations: async (ns: string) => translator(ns, "en"),
  getLocale: async () => "en",
}));
vi.mock("next/navigation", () => ({ redirect: vi.fn() }));
vi.mock("next/cache", () => ({ refresh: vi.fn() }));
vi.mock("@/lib/env", () => ({ env: () => ({ API_INTERNAL_URL: "https://tik.test" }) }));
vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
vi.mock("@resana/ui/toast", () => ({ toast: vi.fn() }));

const id = "chk_demo";
const en = MESSAGES.en;
const initial = { id, status: "queued" };
const challenge = { challenge_id: "step_demo", destination_masked: "•••42" };
const token = { step_up_token: "test-approval" };
const done = {
  id,
  status: "completed",
  result: "verified",
  environment: "sandbox",
  explanation: { en: "Synthetic record confirmed", fa: "نتیجه آزمایشی" },
};
const bad = { type: "problem", status: 422, title: "Try another document" };
const transport = vi.fn<typeof fetch>();
function reply(data: unknown, status = 200) {
  transport.mockResolvedValueOnce(Response.json(data, { status }));
}
function request(index: number) {
  const [url, request] = transport.mock.calls[index]!;
  return {
    path: new URL(String(url)).pathname,
    headers: new Headers(request?.headers),
    method: request?.method,
    data: request?.body ? JSON.parse(String(request.body)) : undefined,
  };
}
const button = (name: string) => screen.getByRole("button", { name });
const change = (input: HTMLElement, value: string) => fireEvent.change(input, { target: { value } });
const accept = () => fireEvent.click(screen.getAllByRole("checkbox").at(-1)!);
const code = async () => {
  const first = await waitFor(() => {
    const input = document.querySelector<HTMLInputElement>('input[autocomplete="one-time-code"]');
    expect(input).toBeEnabled();
    return input!;
  });
  change(first, "۱۲۳۴۵۶");
};
async function consent() {
  const proceed = button(en.selfCheck.continue);
  expect(proceed).toBeDisabled();
  accept();
  fireEvent.click(proceed);
  fireEvent.click(button(en.stepUp.send));
  await code();
}
class Upload {
  static calls: Upload[] = [];
  upload = { onprogress: vi.fn<(event: object) => void>() };
  status = 201;
  responseText = "";
  open = vi.fn();
  abort = vi.fn();
  send = vi.fn(() => Upload.calls.push(this));
  onload = vi.fn();
  onerror = vi.fn();
  finish(body: string) {
    this.responseText = body;
    act(() => {
      this.onload();
    });
  }
}
function upload(index = 0, name = "test.png") {
  const input = document.querySelectorAll<HTMLInputElement>('input[type="file"]')[index]!;
  const file = new File(["synthetic"], name, { type: name.endsWith(".png") ? "image/png" : "text/plain" });
  fireEvent.change(input, { target: { files: [file] } });
  return Upload.calls.at(-1)!;
}
beforeEach(() => {
  vi.clearAllMocks();
  transport.mockReset();
  Upload.calls = [];
  vi.stubGlobal("fetch", transport);
  vi.stubGlobal("XMLHttpRequest", Upload);
});
afterEach(() => {
  for (const [url, req] of transport.mock.calls) {
    expect(new URL(String(url)).origin).toBe("https://tik.test");
    expect(new Headers(req?.headers).has("X-Resana-Org")).toBe(false);
  }
  vi.useRealTimers();
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

it("withdraws consent even while a step-up response is in flight", async () => {
  const pending = Promise.withResolvers<Response>();
  reply(challenge);
  transport.mockImplementationOnce(() => pending.promise);
  renderUI(<SelfCheckWizard type="certificate" lang="en" />, "en");
  await consent();
  await waitFor(() => expect(transport).toHaveBeenCalledTimes(2));
  accept();
  expect(button(en.selfCheck.continue)).toBeDisabled();
  await act(async () => pending.resolve(Response.json(token)));
  expect(transport).toHaveBeenCalledTimes(2);
  expect(screen.queryByText(en.selfCheck.consentCode)).toBeNull();
});

it("includes only the uploaded certificate and retries the same interrupted read", async () => {
  reply(challenge);
  reply(token);
  reply(initial, 201);
  transport.mockRejectedValueOnce(new Error("offline"));
  reply(done);
  renderUI(<SelfCheckWizard type="certificate" lang="en" />, "en");
  ["Excel", "Lab", "2026-01-01"].forEach((value, i) => change(screen.getAllByRole("textbox")[i]!, value));
  upload().finish('{"file_id":"file_cert"}');
  await consent();
  fireEvent.click(await screen.findByRole("button", { name: en.errors.retry }));
  expect(await screen.findByTestId("self-check-result")).toHaveTextContent(done.explanation.en);
  expect(request(0).data).toEqual({ purpose: "consent", self_check_type: "certificate", lang: "en" });
  expect(request(1).data).toEqual({ code: "123456" });
  expect(request(2).data.inputs.certificate).toEqual({
    name: "Excel",
    issuer: "Lab",
    issued_on: "2026-01-01",
    expires_on: null,
    verification_ref: null,
    document_file_ids: ["file_cert"],
  });
  expect(request(2).headers.get("X-Step-Up-Token")).toBe("test-approval");
  expect(request(2).headers.get("Idempotency-Key")).toBeTruthy();
  for (const i of [3, 4]) expect(request(i)).toMatchObject({ method: "GET", path: "/v1/self-checks/" + id });
  expect(screen.getByRole("link")).toHaveAttribute("href", "/wallet");
});

it("does not return stale degree matches and keeps the submitted year numeric", async () => {
  const stale = Promise.withResolvers<Response>();
  transport.mockImplementationOnce(() => stale.promise);
  reply({ items: [{ name_fa: "نمونه" }] });
  reply(challenge);
  reply(token);
  reply({ ...bad, errors: [{ loc: ["body", "field"], msg: "Subject is missing" }] }, 422);
  renderUI(<SelfCheckWizard type="degree" lang="en" />, "en");
  const input = document.querySelector<HTMLInputElement>('[list="unis"]')!;
  change(input, "old");
  await waitFor(() => expect(transport).toHaveBeenCalledTimes(1));
  change(input, "new");
  await waitFor(() => expect(document.querySelector("datalist option")).toHaveValue("نمونه"));
  await act(async () => stale.resolve(Response.json({ items: [{ name_fa: "old" }] })));
  expect(document.querySelector("datalist option")).toHaveValue("نمونه");
  change(document.querySelector<HTMLInputElement>('input[inputmode="numeric"]')!, "2024");
  fireEvent.click(screen.getAllByRole("checkbox")[0]!);
  await consent();
  expect(await screen.findByText(/Subject is missing/)).toBeVisible();
  expect(request(4).data.inputs.degree).toMatchObject({ university: "new", graduation_year: 2024, abroad: true });
});

it.each(["work_email", "employer_confirmation", "client_document"])(
  "checks the selected employment method %s",
  async (method) => {
    reply(challenge);
    reply(token);
    reply({ ...initial, next: "work_email_otp", challenge });
    reply(bad, 422);
    reply({ status: "queued" });
    reply({ ...done, status: "manual_review", result: null });
    renderUI(<SelfCheckWizard type="employment" lang="en" />, "en");
    const inputs = screen.getAllByRole("textbox");
    change(inputs[0]!, "Test company");
    change(inputs[1]!, "Operator");
    change(inputs[3]!, "2026-01-01");
    change(inputs[4]!, "work@example.test");
    fireEvent.click(screen.getAllByRole("checkbox")[0]!);
    expect(inputs[3]).toBeDisabled();
    change(screen.getAllByRole("combobox")[1]!, method);
    if (method === "employer_confirmation") change(screen.getAllByRole("textbox")[4]!, "hr@example.test");
    if (method === "client_document") upload().finish('{"file_id":"file_proof"}');
    await consent();
    await screen.findByText(/•••42/);
    await waitFor(() => expect(transport).toHaveBeenCalledTimes(3));
    await code();
    expect(await screen.findByText(en.selfCheck.badCode)).toBeVisible();
    await code();
    await screen.findByTestId("self-check-result");
    expect(request(2).data.inputs.employment).toMatchObject({
      current: true,
      period_to: null,
      method,
      work_email: method === "work_email" ? "work@example.test" : null,
      hr_contact: method === "employer_confirmation" ? "hr@example.test" : null,
      document_file_ids: method === "client_document" ? ["file_proof"] : [],
    });
    expect(request(4).data).toEqual({ challenge_id: challenge.challenge_id, code: "123456" });
  },
);

it("omits incomplete referee rows and limits adding more than five", async () => {
  reply(challenge);
  reply(token);
  reply(initial);
  reply(done);
  renderUI(<SelfCheckWizard type="reference" lang="en" />, "en");
  for (let i = 0; i < 2; i++) fireEvent.click(button(en.selfCheck.addReferee));
  expect(screen.queryByText(en.selfCheck.addReferee)).toBeNull();
  const inputs = screen.getAllByRole("textbox");
  ["Sample", "review@example.test", "Lab", "Incomplete"].forEach((s, n) => change(inputs[n]!, s));
  change(screen.getAllByRole("combobox")[0]!, "peer");
  await consent();
  await screen.findByTestId("self-check-result");
  expect(request(2).data).toMatchObject({
    accepted_consent: true,
    inputs: {},
    referees: [{ name: "Sample", relationship: "peer", contact: "review@example.test", company: "Lab" }],
  });
});

it("keeps identity details out of URLs across rejected code and interrupted status", async () => {
  reply({ ...bad, errors: [{ loc: ["national_id"], msg: "Check the number" }] }, 422);
  reply({ ...initial, next: "otp", challenge });
  reply(bad, 422);
  reply({ status: "queued" });
  reply({ ...done, id: "unrelated" });
  reply(done);
  renderUI(<IdentityWizard lang="en" />, "en");
  const start = button(en.verifyIdentity.send);
  expect(start).toBeDisabled();
  ["0000000000", "000123", "Sample"].forEach((value, n) => change(screen.getAllByRole("textbox")[n]!, value));
  accept();
  fireEvent.click(start);
  expect(await screen.findByText("Check the number")).toBeVisible();
  await waitFor(() => expect(button(en.verifyIdentity.send)).toBeEnabled());
  fireEvent.click(button(en.verifyIdentity.send));
  await code();
  expect(await screen.findByText(en.verifyIdentity.badCode)).toBeVisible();
  await code();
  expect(await screen.findByText(en.errors.checkProgress)).toBeVisible();
  expect(screen.queryByText(done.explanation.en)).toBeNull();
  fireEvent.click(button(en.errors.retry));
  expect(await screen.findByTestId("identity-result")).toHaveTextContent(en.verifyIdentity.sandbox);
  expect(request(1).data).toMatchObject({ national_id: "0000000000", accepted_consent: true });
  expect(request(2).path).toBe("/v1/identity-checks/" + id + "/otp/confirm");
  expect(transport.mock.calls.every(([url]) => !String(url).includes("0000000000"))).toBe(true);
});

it("requires the front image for optional identity review and clears the first error after retry", async () => {
  reply(initial);
  reply({ ...done, fallback_offered: true, result: "unable_to_verify" });
  reply(bad, 422);
  reply({ ...initial, status: "manual_review" });
  renderUI(<IdentityWizard lang="fa" />, "fa");
  change(screen.getAllByRole("textbox")[0]!, "0000000000");
  accept();
  fireEvent.click(button(MESSAGES.fa.verifyIdentity.send));
  const submit = await screen.findByRole("button", { name: MESSAGES.fa.verifyIdentity.fallbackSend });
  expect(submit).toBeDisabled();
  upload().finish('{"file_id":"front"}');
  upload().finish('{"file_id":"back"}');
  fireEvent.click(submit);
  await screen.findByText(bad.title);
  await waitFor(() => expect(button(MESSAGES.fa.verifyIdentity.fallbackSend)).toBeEnabled());
  fireEvent.click(button(MESSAGES.fa.verifyIdentity.fallbackSend));
  await screen.findByTestId("identity-result");
  expect(screen.queryByText(bad.title)).toBeNull();
  expect(request(3).data).toMatchObject({ card_front_file_id: "front", card_back_file_id: "back", lang: "fa" });
});

it("stops scheduled reads after leaving a check", async () => {
  vi.useFakeTimers();
  reply(initial);
  const onResult = vi.fn();
  const view = renderUI(<CheckProgress id={id} message="Checking" onResult={onResult} />);
  await act(() => vi.advanceTimersByTimeAsync(500));
  view.unmount();
  await act(() => vi.advanceTimersByTimeAsync(10000));
  expect(transport).toHaveBeenCalledTimes(1);
  expect(onResult).not.toHaveBeenCalled();
});

it("discards a challenge when audience, fields or expiry change", async () => {
  reply(challenge);
  reply(challenge);
  reply(token);
  reply(bad, 422);
  renderUI(
    <ShareBuilder
      defaultDays={30}
      preselected="key"
      credentials={[{ id: "key", type: "degree", title: "Degree", fields: ["Major", "Grade"], sandbox: true }]}
      orgs={[
        { id: "a", name: "A" },
        { id: "b", name: "B" },
      ]}
    />,
    "en",
  );
  expect(button(en.shareNew.send)).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: "Major" }));
  fireEvent.click(button(en.shareNew.send));
  await screen.findByText(/•••42/);
  change(screen.getAllByRole("combobox")[0]!, "org");
  expect(screen.queryByText(/•••42/)).toBeNull();
  change(screen.getAllByRole("combobox")[1]!, "b");
  change(screen.getAllByRole("combobox")[2]!, "90");
  fireEvent.click(screen.getByRole("checkbox", { name: "Major" }));
  expect(button(en.shareNew.send)).toBeDisabled();
  fireEvent.click(screen.getByRole("checkbox", { name: "Grade" }));
  fireEvent.click(button(en.shareNew.send));
  await code();
  await waitFor(() => expect(toast).toHaveBeenCalled());
  expect(request(1).data.share).toEqual({
    audience: { type: "org", org_id: "b" },
    credential_ids: ["key"],
    disclosed_fields: { key: ["Grade"] },
    expires_in_days: 90,
  });
  expect(request(1).data.share).toEqual(request(3).data);
  expect(request(3).headers.get("X-Step-Up-Token")).toBe("test-approval");
  fireEvent.click(screen.getByRole("checkbox", { name: "Degree" }));
  expect(screen.queryByRole("checkbox", { name: "Grade" })).toBeNull();
});

it("disallows an empty organization as a share audience", () => {
  renderUI(
    <ShareBuilder
      defaultDays={30}
      orgs={[]}
      credentials={[{ id: "key", type: "degree", title: "Degree", fields: ["Field"], sandbox: false }]}
    />,
    "en",
  );
  fireEvent.click(screen.getByRole("checkbox", { name: "Degree" }));
  fireEvent.click(screen.getByRole("checkbox", { name: "Field" }));
  expect(button(en.shareNew.send)).toBeEnabled();
  change(screen.getAllByRole("combobox")[0]!, "org");
  expect(button(en.shareNew.send)).toBeDisabled();
});

it("binds a resent code to the replacement challenge only", async () => {
  reply(bad, 422);
  reply(challenge);
  reply(bad, 422);
  reply({ ...challenge, challenge_id: "new" });
  reply(token);
  const onToken = vi.fn();
  renderUI(<StepUp payload={{ purpose: "consent" }} onToken={onToken} />, "en");
  fireEvent.click(button(en.stepUp.send));
  await screen.findByText(bad.title);
  await waitFor(() => expect(button(en.stepUp.send)).toBeEnabled());
  fireEvent.click(button(en.stepUp.send));
  await code();
  await screen.findByText(en.stepUp.invalid);
  await waitFor(() => expect(button(en.stepUp.resend)).toBeEnabled());
  fireEvent.click(button(en.stepUp.resend));
  await waitFor(() => expect(screen.queryByText(en.stepUp.invalid)).toBeNull());
  await code();
  await waitFor(() => expect(onToken).toHaveBeenCalledExactlyOnceWith("test-approval"));
  expect(request(4).path).toBe("/v1/step-up/challenges/new/verify");
});

it("leaves a hidden credential private if the profile update failed", async () => {
  reply(bad, 422);
  reply({});
  renderUI(<VisibilitySwitch id="cert" initial={false} sandbox={false} />, "en");
  const control = screen.getByRole("switch");
  fireEvent.click(control);
  await waitFor(() => expect(toast).toHaveBeenCalled());
  expect(control).not.toBeChecked();
  await waitFor(() => expect(control).toBeEnabled());
  fireEvent.click(control);
  await waitFor(() => expect(control).toBeChecked());
  expect(request(1).data).toEqual({ visibility: true });
});

it.each(["export", "share", "revoke"])(
  "reports rejected credential action %s without silent success",
  async (action) => {
    reply(challenge);
    reply(token);
    reply(bad, 422);
    if (action === "export") {
      renderUI(<ExportButton id="cert" />, "en");
      fireEvent.click(button(en.credential.export));
      fireEvent.click(button(en.credential.exportSend));
    } else if (action === "share") {
      renderUI(<ConfirmShare id="prepared" />, "en");
      fireEvent.click(button(en.shares.confirm));
    } else {
      renderUI(<RevokeConsent id="consent" />, "en");
      fireEvent.click(button(en.me.revoke));
      fireEvent.click(button(en.me.revokeSend));
    }
    await code();
    await waitFor(() =>
      expect(toast).toHaveBeenCalledWith(expect.objectContaining({ title: bad.title, tone: "danger" })),
    );
    expect(request(2).headers.get("X-Step-Up-Token")).toBe("test-approval");
  },
);

it("discards removed and malformed uploads, including a late completion", () => {
  const onFileId = vi.fn();
  const view = renderUI(<UploadField name="attachment" label="Attach" onFileId={onFileId} />, "en");
  upload(0, "bad.txt");
  expect(Upload.calls).toHaveLength(0);
  const old = upload();
  act(() => old.upload.onprogress({ lengthComputable: true, loaded: 5, total: 10 }));
  fireEvent.click(screen.getByRole("button"));
  expect(old.abort).toHaveBeenCalledOnce();
  old.finish('{"file_id":"stale"}');
  expect(onFileId).toHaveBeenLastCalledWith(null);
  upload().finish("not-json");
  upload().finish("{}");
  expect(toast).toHaveBeenCalledTimes(3);
  const newest = upload();
  newest.finish('{"file_id":"current"}');
  expect(onFileId).toHaveBeenLastCalledWith("current");
  expect(view.container.querySelector('input[type="hidden"]')).toHaveValue("current");
});
