import { beforeEach, expect, it, vi } from "vitest";
import { createShare, deleteCredential } from "./actions";

const { call, redirect } = vi.hoisted(() => ({ call: vi.fn(), redirect: vi.fn() }));
let language = "fa";
vi.mock("@/lib/api/raw", () => ({ call }));
vi.mock("@/lib/api/client", () => ({ isProblem: vi.fn() }));
vi.mock("next/navigation", () => ({ redirect }));
vi.mock("next-intl/server", () => ({ getLocale: async () => language }));
vi.mock("next/cache", () => ({ refresh: vi.fn() }));

beforeEach(() => vi.clearAllMocks());

it.each(["fa", "en"])("returns to the wallet in %s after a successful save", async (locale) => {
  language = locale;
  const prefix = locale === "en" ? "/en" : "";
  call.mockResolvedValueOnce({ response: { status: 201, ok: true }, data: { id: "shr_8" } });
  await createShare(
    { credential_ids: ["cred_1"], audience: { type: "link" }, disclosed_fields: {}, expires_in_days: 1 },
    "fixture",
    "attempt",
  );
  expect(redirect).toHaveBeenCalledExactlyOnceWith(prefix + "/wallet/shares/shr_8");
  const form = new FormData();
  form.set("id", "cred_1");
  call.mockResolvedValueOnce({ response: { status: 204, ok: true } });
  await deleteCredential(form);
  expect(redirect).toHaveBeenNthCalledWith(2, prefix + "/wallet");
});
