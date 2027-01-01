import { afterEach, expect, it, vi } from "vitest";
import { translator } from "@/test/intl";
import { saveSettings } from "./actions";

const patch = vi.hoisted(() => vi.fn());
let locale: "en" | "fa" = "en";
vi.mock("@/lib/api/client", () => ({ api: async () => ({ PATCH: patch }) }));
vi.mock("@/lib/api/raw", () => ({ call: vi.fn() }));
vi.mock("next/cache", () => ({ refresh: vi.fn() }));
vi.mock("next-intl/server", () => ({
  getTranslations: async (namespace: string) => translator(namespace, locale),
}));

afterEach(() => vi.clearAllMocks());

it.each(["en", "fa"] as const)("keeps the draft when the last invitation channel is unchecked in %s", async (lang) => {
  locale = lang;
  patch.mockResolvedValue({ response: { ok: true, status: 200 } });
  const form = new FormData();
  form.set("version", "7");
  form.set("invite_expiry_days", "۳");
  const title = expect.stringMatching(lang === "en" ? /at least one/i : /حداقل یک/);
  expect(await saveSettings(form)).toMatchObject({
    ok: false,
    error: { status: 422, title, fields: { invite_channels: title } },
  });
  expect(patch).not.toHaveBeenCalled();

  form.append("invite_channels", "email");
  form.append("invite_channels", "sms");
  expect(await saveSettings(form)).toMatchObject({ ok: true });
  expect(patch).toHaveBeenCalledExactlyOnceWith("/v1/org/settings", {
    headers: { "If-Match": '"7"' },
    body: expect.objectContaining({ invite_channels: ["email", "sms"], invite_expiry_days: 3 }),
  });
});
