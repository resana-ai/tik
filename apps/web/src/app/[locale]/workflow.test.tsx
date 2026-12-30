import { fireEvent, screen, waitFor } from "@testing-library/react";
import type { NextRequest } from "next/server";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { MESSAGES, renderUI, translator } from "@/test/intl";
import { call, callFile, callText } from "@/lib/api/raw";
import { ApiError, ifMatch, optional, unwrap } from "@/lib/api/server";
import { hasSession } from "@/lib/session";
import { POST as upload } from "../api/uploads/route";
import { GET as access } from "../api/request-access/route";
import { VerifyForm } from "./(public)/verify/verify-form";
import { verifyCredential } from "./(public)/verify/actions";
import { RequestViews } from "./(app)/requests/request-views";
import { NewRequestForm } from "./(app)/requests/new/new-request-form";
import { PackageForm } from "./(app)/packages/package-form";
import { DecisionForm } from "./(app)/console/ops/decision-form";
import { claimTask, decideDispute, decideTask } from "./(app)/console/actions";
import { archivePackage } from "./(app)/packages/actions";
import { addToWallet, openDispute, respondNotice } from "./(app)/me/actions";
import { deleteCredential, revokeShare, saveMySettings } from "./(app)/wallet/actions";

const transport = vi.fn<typeof fetch>();
const jar = new Map([["tik_org", { value: "org_demo" }]]);
vi.mock("next/headers", () => ({ cookies: async () => jar, headers: async () => new Headers() }));
vi.mock("next-intl/server", () => ({
  getTranslations: async (ns: string) => translator(ns, "en"),
  getLocale: async () => "en",
}));
vi.mock("next/navigation", () => ({
  redirect: (path: string) => {
    throw new Error(path);
  },
  notFound: () => {
    throw new Error("Not found");
  },
}));
vi.mock("next/cache", () => ({ refresh: vi.fn() }));
vi.mock("@/lib/env", () => ({
  env: () => ({
    API_INTERNAL_URL: "https://api.test",
    APP_URL: "https://web.test",
    SESSION_SECRET: "test-only",
  }),
}));
vi.mock("@/i18n/navigation", () => ({ Link: "a" }));
vi.mock("@resana/ui/toast", () => ({ toast: vi.fn() }));

const en = MESSAGES.en;
beforeEach(() => {
  vi.stubGlobal("fetch", transport);
  transport.mockReset();
  jar.set("tik_session", { value: "synthetic" });
});
afterEach(() => {
  vi.unstubAllGlobals();
});
function reply(data: unknown, status = 200) {
  transport.mockResolvedValueOnce(Response.json(data, { status }));
}
function form(fields: Record<string, string> = {}) {
  const data = new FormData();
  for (const [key, value] of Object.entries(fields)) data.set(key, value);
  return data;
}
function body(index = 0) {
  return JSON.parse(String(transport.mock.calls[index]![1]?.body));
}

it.each(["en", "fa"] as const)("provides a claim-free receipt and drops stale verification in %s", async (language) => {
  const t = MESSAGES[language].verifyPage;
  const valid = language === "fa";
  reply({
    ok: valid,
    signature: { valid },
    issuer: { did: "did:test:issuer", trusted: valid },
    expiry: { valid },
    status: { revocation: valid ? "valid" : "set" },
    environment: "sandbox",
    disclosed_claims: { name: "Example holder", scores: { test: 4 } },
  });
  renderUI(<VerifyForm />, language);
  const field = screen.getByRole("textbox", { name: t.label });
  const submit = screen.getByRole("button", { name: t.check });
  expect(submit).toBeDisabled();
  fireEvent.change(field, { target: { value: "{" } });
  fireEvent.click(submit);
  expect(await screen.findByText(t.errors.json)).toBeVisible();
  expect(transport).not.toHaveBeenCalled();
  fireEvent.change(field, { target: { value: valid ? '{"id":"demo"}' : "test-presentation" } });
  fireEvent.click(submit);
  const result = await screen.findByTestId("verify-result");
  expect(result).toHaveTextContent(valid ? t.ok : t.notOk);
  expect(result).toHaveTextContent(t.sandbox);
  expect(result).toHaveTextContent("Example holder");
  const receipt = screen.getByRole("link").getAttribute("href")!;
  const text = decodeURIComponent(receipt.split(",")[1]!);
  expect(JSON.parse(text)).toMatchObject({ verified: valid, signature_valid: valid });
  expect(text).not.toMatch(/Example holder|scores|test-presentation/);
  const headers = new Headers(transport.mock.calls[0]![1]!.headers);
  expect(headers.has("Authorization")).toBe(false);
  expect(headers.has("X-Resana-Org")).toBe(false);
  expect(body()).toEqual(valid ? { vc: { id: "demo" } } : { sd_jwt: "test-presentation" });
  fireEvent.change(field, { target: { value: "different" } });
  expect(screen.queryByTestId("verify-result")).toBeNull();
});
it("declines oversized or blank presentations before submission", async () => {
  for (const input of [" ", "x".repeat(60001)]) expect(await verifyCredential(input)).toEqual({ error: "empty" });
  expect(transport).not.toHaveBeenCalled();
  reply({}, 503);
  expect(await verifyCredential("sample")).toEqual({ error: "failed" });
});

it("retains the recruiter draft on missing contact and limits custom checks to available types", async () => {
  const t = en.newRequest;
  const options = ["one", "two"].map((id) => ({ id, name: id, price: "0", checks: ["degree"], slaDays: 2 }));
  renderUI(<NewRequestForm packages={options} active={["degree", "reference"]} />, "en");
  expect(screen.getByRole("option", { name: "Persian" })).toHaveValue("fa");
  expect(screen.getByRole("option", { name: "English" })).toHaveProperty("selected", true);
  fireEvent.click(screen.getAllByRole("radio")[1]!);
  expect(screen.getAllByRole("radio")[1]).toBeChecked();
  fireEvent.click(screen.getByRole("button", { name: t.custom }));
  const submit = screen.getByRole("button", { name: t.submit });
  expect(submit).toBeDisabled();
  expect(screen.getAllByRole("checkbox")).toHaveLength(2);
  fireEvent.click(screen.getAllByRole("checkbox")[1]!);
  expect(screen.getByRole("checkbox", { name: t.requireManager })).toBeChecked();
  const name = document.querySelector<HTMLInputElement>('[name="name"]')!;
  fireEvent.change(name, { target: { value: "Demo" } });
  fireEvent.click(submit);
  expect(await screen.findByText("Contact details required")).toBeVisible();
  expect(transport).not.toHaveBeenCalled();
  expect(name).toHaveValue("Demo");
  fireEvent.click(screen.getByRole("button", { name: t.fromPackage }));
  expect(screen.getAllByRole("radio")[1]).toBeChecked();
});

it("saves just the chosen package checks and reference policy", async () => {
  reply({ id: "pkg" }, 201);
  renderUI(<PackageForm />, "en");
  const [fa, english] = screen.getAllByRole("textbox");
  fireEvent.change(fa!, { target: { value: "آزمون" } });
  fireEvent.change(english!, { target: { value: "Starter" } });
  fireEvent.click(screen.getAllByRole("checkbox")[4]!);
  fireEvent.click(screen.getByRole("button", { name: en.packages.create }));
  await waitFor(() => expect(transport).toHaveBeenCalledOnce());
  expect(body()).toMatchObject({ name_en: "Starter", checks: [{ type: "reference", require_manager: true }] });
  expect(new Headers(transport.mock.calls[0]![1]!.headers).get("X-Resana-Org")).toBe("org_demo");
});

it("keeps private view labels and terms out of copied filter links", async () => {
  const filters = { status: "in_progress", q: "private", cursor: "old" };
  reply({ items: [{ id: "view", name: "Team label", filters }] });
  reply({});
  renderUI(<>{await RequestViews({ locale: "en", filters })}</>, "en");
  expect(screen.getByRole("link", { name: "Team label" })).toHaveAttribute("aria-current", "page");
  fireEvent.click(screen.getByText("Save or share these filters"));
  fireEvent.click(screen.getByRole("button", { name: "Copy filter link" }));
  const url = await screen.findByRole("textbox", { name: "Select and copy this link" });
  expect(url).toHaveValue("https://web.test/en/requests?status=in_progress");
  fireEvent.change(screen.getByRole("textbox", { name: "Private view name" }), { target: { value: "Mine" } });
  fireEvent.click(screen.getByRole("button", { name: "Pin this view" }));
  await waitFor(() => expect(transport).toHaveBeenCalledTimes(2));
  expect(body(1)).toEqual({ name: "Mine", filters: { q: "private", status: "in_progress" } });
});

it("preserves the ordinary list if pinned views are not available", async () => {
  reply({}, 403);
  expect(await RequestViews({ locale: "fa", filters: {} })).toBeNull();
  reply({}, 503);
  renderUI(<>{await RequestViews({ locale: "en", filters: {} })}</>, "en");
  expect(screen.getByRole("status")).toHaveTextContent("Pinned views are unavailable");
});

it.each(["hr_contact_discovery", "domain_confirmation", "other"])(
  "prevents second approval by the same person for %s",
  (kind) => {
    const task = {
      id: "review",
      kind,
      status: "awaiting_second_approval",
      priority: 0,
      check_id: null,
      dispute_id: null,
      assignee: null,
      second_approver: null,
      needs_two_person: true,
      sla_due_at: null,
      context: {},
      proposal: { by: "first" },
      created_at: "2026-01-01",
    };
    renderUI(<DecisionForm task={task} me="first" />, "en");
    expect(screen.getByRole("button", { name: en.console.approveSecond })).toBeDisabled();
    expect(screen.getByText(en.console.waitingSecond)).toBeVisible();
    expect(screen.getByRole("combobox")).toHaveValue(kind === "hr_contact_discovery" ? "found" : "verified");
    expect(transport).not.toHaveBeenCalled();
  },
);

it("sends only explicit task details and does not submit incomplete structured findings", async () => {
  const data = form({
    id: "case",
    reason: "Reviewed",
    verified: "{",
    source_confirmed: "on",
    source: "Recorded",
    outcome: "verified",
  });
  expect((await decideTask(data)).ok).toBe(false);
  expect(transport).not.toHaveBeenCalled();
  data.set("verified", '{"year":2026}');
  for (const method of [claimTask, decideTask, decideDispute]) {
    reply({});
    expect((await method(data)).ok).toBe(true);
  }
  expect(body(1)).toEqual({
    reason: "Reviewed",
    decision: {
      outcome: "verified",
      verified: { year: 2026 },
      source: "Recorded",
      source_confirmed: true,
    },
  });
  for (const [, init] of transport.mock.calls) expect(new Headers(init?.headers).has("X-Resana-Org")).toBe(false);
});

it("preserves separate wallet, notice, dispute, settings, share and archive actions", async () => {
  const data = form({
    id: "record",
    check_id: "chk",
    notice_id: "notice",
    evidence: "attachment",
    _idem: "op",
    language: "en",
    response: "Reply",
    notify_email: "on",
    default_share_expiry_days: "7",
  });
  data.append("evidence", "");
  for (const method of [
    addToWallet,
    respondNotice,
    openDispute,
    saveMySettings,
    revokeShare,
    deleteCredential,
    archivePackage,
  ]) {
    reply({});
    expect((await method(data)).ok).toBe(true);
  }
  expect(body(1)).toEqual({ response: "Reply" });
  expect(body(2).evidence_file_ids).toEqual(["attachment"]);
  expect(body(3)).toMatchObject({ notify: { email: true }, default_share_expiry_days: 7 });
  for (const [url, options] of transport.mock.calls.slice(-3)) {
    expect(options?.method).toBe("DELETE");
    expect(String(url)).toMatch(/record$/);
  }
});

it("forwards a document only to the private upload endpoint with an individual session", async () => {
  const data = form({ kind: "id_card" });
  data.append("file", new File(["sample"], "example.png", { type: "image/png" }));
  const req = {
    headers: new Headers({ host: "web.test", origin: "https://web.test" }),
    formData: async () => data,
  } as NextRequest;
  jar.delete("tik_session");
  expect((await upload(req)).status).toBe(401);
  jar.set("tik_session", { value: "synthetic" });
  req.headers.set("content-length", String(11 * 1024 * 1024));
  expect((await upload(req)).status).toBe(413);
  req.headers.delete("content-length");
  expect(transport).not.toHaveBeenCalled();
  transport.mockRejectedValueOnce(new Error("offline"));
  expect((await upload(req)).status).toBe(504);
  reply({ file_id: "demo" }, 201);
  const response = await upload(req);
  expect(response.status).toBe(201);
  expect(response.headers.get("cache-control")).toBe("no-store");
  expect(await response.json()).toEqual({ file_id: "demo" });
  const [url, init] = transport.mock.calls[1]!;
  expect(url).toBe("https://api.test/v1/uploads");
  expect(new Headers(init?.headers).get("Authorization")).toBe("Bearer synthetic");
  expect((init?.body as FormData).get("kind")).toBe("id_card");
});

it("checks view access separately from reports and stores no user data in cache", async () => {
  const me = {
    id: "sample_person",
    org_id: "org_demo",
    can_request: false,
    relations: ["viewer"],
    scopes: ["tik.requests:read", "tik.reports:read"],
  };
  const check = (area: string) => access(new Request("https://web.test/api/request-access?area=" + area));
  expect(await hasSession()).toBe(true);
  expect((await check("other")).status).toBe(400);
  reply({}, 401);
  expect((await check("requests")).status).toBe(401);
  reply({}, 503);
  expect((await check("reports")).status).toBe(503);
  reply(me);
  expect((await check("reports")).status).toBe(403);
  reply(me);
  const response = await check("requests");
  expect(response.status).toBe(200);
  expect(response.headers.get("cache-control")).toContain("no-store");
  const data = await response.json();
  expect(Object.keys(data)).toEqual(["stamp"]);
  expect(data.stamp).not.toMatch(/org_demo|sample_person/);
  reply({ ...me, relations: ["hiring_manager"] });
  expect((await check("reports")).status).toBe(200);
});

it("handles optional resources, expired sign-in, version headers and binary errors", async () => {
  expect(ifMatch(3)).toEqual({ "If-Match": '"3"' });
  const problem = { type: "problem", status: 409, title: "Changed" };
  const conflict = { response: Response.json(problem, { status: 409 }), error: problem };
  expect(() => unwrap(conflict)).toThrow(ApiError);
  for (const status of [403, 404]) expect(optional({ response: new Response(null, { status }) })).toBeNull();
  expect(() => unwrap({ response: new Response(null, { status: 404 }) })).toThrow("Not found");
  expect(() => unwrap({ response: new Response(null, { status: 401 }) })).toThrow("/api/auth/refresh");
  expect(unwrap({ response: new Response(""), data: "ok" })).toBe("ok");
  transport.mockResolvedValueOnce(new Response("example"));
  expect(await callText("/v1/record", { personal: false })).toBe("example");
  reply(problem, 409);
  expect(await callFile("/v1/export", { personal: false })).toMatchObject({ ok: false, status: 409, problem });
  transport.mockResolvedValueOnce(new Response("test"));
  expect((await callFile("/v1/export")).ok).toBe(true);
  transport.mockResolvedValueOnce(new Response("invalid", { status: 500 }));
  expect((await call("GET", "/v1/items", { query: { q: "Search", cursor: null } })).data).toBeUndefined();
  expect(String(transport.mock.calls.at(-1)![0])).toBe("https://api.test/v1/items?q=Search");
});
