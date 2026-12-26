import { afterEach, expect, it, vi } from "vitest";
import { createRequest, pinRequestView, remindCandidate, unpinRequestView } from "./actions";

const call = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/raw", () => ({ call }));
const post = vi.hoisted(() => vi.fn());
const redirect = vi.hoisted(() => vi.fn());
vi.mock("@/lib/api/client", () => ({ api: async () => ({ POST: post }) }));
vi.mock("next/navigation", () => ({ redirect }));
vi.mock("@/lib/actions", () => ({ settle: vi.fn(), idempotency: vi.fn() }));

afterEach(() => vi.clearAllMocks());

it.each([
  ["en", "fa", "/en/requests/req_42"],
  ["fa", "en", "/requests/req_42"],
  ["//example.test", "en", "/requests/req_42"],
])("keeps the recruiter's interface in %s when inviting someone in %s", async (ui, language, expected) => {
  post.mockResolvedValue({ data: { id: "req_42" }, response: { status: 201 } });
  const form = new FormData();
  form.set("return_locale", ui);
  form.set("locale", language);
  form.set("email", "applicant@example.test");
  form.set("package_id", "pkg_custom");
  await createRequest(form);
  expect(post).toHaveBeenCalledWith(
    "/v1/verification-requests",
    expect.objectContaining({
      body: expect.objectContaining({ package_id: "pkg_custom", locale: language }),
    }),
  );
  expect(redirect).toHaveBeenCalledExactlyOnceWith(expected);
});

it.each(["en", "fa"])("asks for an invitation contact in %s before contacting the API", async (lang) => {
  const form = new FormData();
  form.set("return_locale", lang);
  form.set("mobile", "   ");
  const response = await createRequest(form);
  expect(response).toMatchObject({
    ok: false,
    error: { status: 422, fields: { candidate: expect.stringMatching(lang === "en" ? /mobile/ : /شماره/) } },
  });
  expect(post).not.toHaveBeenCalled();
});

it("scopes a correction to exactly the selected check", async () => {
  const form = new FormData();
  form.set("id", "req_1");
  form.set("check_id", "chk_degree");
  await remindCandidate(form);
  expect(call).toHaveBeenCalledWith("POST", "/v1/verification-requests/req_1/remind", {
    query: { check_id: "chk_degree" },
  });
});

it("rejects a malformed check instead of sending an unscoped reminder", async () => {
  const form = new FormData();
  form.set("id", "req_1");
  form.set("check_id", "../identity");
  await expect(remindCandidate(form)).rejects.toThrow("Invalid check_id");
  expect(call).not.toHaveBeenCalled();
});

it("saves only the current filters and never the list position or selection", async () => {
  const form = new FormData();
  for (const [key, value] of Object.entries({
    name: "This shift",
    q: " Private ",
    status: "in_progress",
    sort: "due",
    overdue: "false",
    check_status: "awaiting_input",
    cursor: "person-id",
    selected: "request_100",
    candidate: "usr_2",
  }))
    form.set(key, value);
  await pinRequestView(form);
  expect(call).toHaveBeenCalledWith("POST", "/v1/me/request-views", {
    headers: undefined,
    body: {
      name: "This shift",
      filters: { q: "Private", status: "in_progress", sort: "due", overdue: "false", check_status: "awaiting_input" },
    },
  });
  form.set("view_id", "../someone-else");
  await expect(unpinRequestView(form)).rejects.toThrow("Invalid view_id");
  expect(call).toHaveBeenCalledTimes(1);
});
