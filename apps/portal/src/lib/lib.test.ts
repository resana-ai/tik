import { beforeEach, describe, expect, it, vi } from "vitest";

const jar = new Map<string, string>();
const redirects: string[] = [];

vi.mock("next/headers", () => ({
  cookies: async () => ({
    get: (name: string) => (jar.has(name) ? { value: jar.get(name) } : undefined),
    has: (name: string) => jar.has(name),
    set: (name: string, value: string) => void jar.set(name, value),
    delete: (name: string) => void jar.delete(name),
  }),
}));
vi.mock("next-intl/server", () => ({ getLocale: async () => "fa" }));
vi.mock("@/i18n/navigation", () => ({
  redirect: ({ href, locale }: { href: string; locale: string }) => {
    redirects.push(`${locale}:${href}`);
    throw new Error("NEXT_REDIRECT");
  },
}));
vi.mock("next/navigation", () => ({
  redirect: (to: string) => {
    redirects.push(to);
    throw new Error("NEXT_REDIRECT");
  },
  notFound: () => {
    throw new Error("NEXT_NOT_FOUND");
  },
}));

import { need, slug } from "./api";
import { clearFlow, readFlow, saveFlow } from "./flow";
import { int, latin, text } from "./form";
import { go, safeId, signIn } from "./nav";

beforeEach(() => {
  jar.clear();
  redirects.length = 0;
});

describe("ids that go into an API path", () => {
  it("accepts the ids Tik mints and refuses anything that could change the path", () => {
    expect(safeId("chk_01JA5M3K9A")).toBe("chk_01JA5M3K9A");
    expect(() => safeId("../../v1/ops")).toThrow();
    expect(() => safeId("a b")).toThrow();
    expect(() => safeId("ab")).toThrow(); // too short
    expect(() => safeId(null)).toThrow();
    expect(() => safeId("short_token", 20)).toThrow();
  });
});

describe("where an action sends the person next", () => {
  it("keeps the language and says what happened in the query", async () => {
    await expect(go("/c/abc", { step: "code", error: undefined })).rejects.toThrow("NEXT_REDIRECT");
    expect(redirects).toEqual(["fa:/c/abc?step=code"]);
  });

  it("sends a signed-out person to sign in and back to the same page", async () => {
    await expect(signIn("/c/abc/references")).rejects.toThrow("NEXT_REDIRECT");
    expect(redirects[0]).toBe("/api/auth/login?returnTo=%2Fc%2Fabc%2Freferences");
  });
});

describe("answers of the API", () => {
  it("reads the slug of a problem, from its code or its type", () => {
    expect(
      slug({
        ok: false,
        status: 403,
        problem: { type: "https://tik.resana.ai/problems/consent-required", title: "", status: 403 },
      }),
    ).toBe("consent-required");
    expect(
      slug({ ok: false, status: 410, problem: { type: "x", title: "", status: 410, code: "token_invalid" } }),
    ).toBe("token_invalid");
    expect(slug({ ok: false, status: 500 })).toBe("http-500");
  });

  it("signs a person in on 401, shows a clean page on 404 and an error otherwise", () => {
    expect(() => need({ ok: false, status: 401 }, "/c/abc")).toThrow("NEXT_REDIRECT");
    expect(() => need({ ok: false, status: 404 }, "/c/abc")).toThrow("NEXT_NOT_FOUND");
    expect(() => need({ ok: false, status: 500 }, "/c/abc")).toThrow("API 500");
    expect(need({ ok: true, status: 200, data: { a: 1 } }, "/")).toEqual({ a: 1 });
  });
});

describe("the two-step flow cookie", () => {
  it("remembers what the first step decided, for that subject only", async () => {
    await saveFlow({ kind: "consent", subject: "tok1", challenge_id: "otp_1", data: { check_ids: ["chk_1"] } });
    expect((await readFlow("consent", "tok1"))?.challenge_id).toBe("otp_1");
    expect(await readFlow("consent", "tok2")).toBeNull();
    expect(await readFlow("revoke", "tok1")).toBeNull();
    await clearFlow();
    expect(await readFlow("consent", "tok1")).toBeNull();
  });

  it("ignores a cookie that was changed", async () => {
    await saveFlow({ kind: "consent", subject: "tok1", challenge_id: "otp_1" });
    const [payload, signature] = (jar.get("tik_portal_flow") as string).split(".");
    jar.set(
      "tik_portal_flow",
      `${Buffer.from(JSON.stringify({ kind: "consent", subject: "tok1", challenge_id: "otp_evil" })).toString("base64url")}.${signature}`,
    );
    expect(payload).toBeTruthy();
    expect(await readFlow("consent", "tok1")).toBeNull();
  });
});

describe("form reading", () => {
  it("reads text and Persian digits the way people type them", () => {
    const form = new FormData();
    form.set("a", "  ۱۴۰۳ ");
    expect(text(form, "a")).toBe("۱۴۰۳");
    expect(latin("۱۴۰۳")).toBe("1403");
    expect(int(form, "a")).toBe(1403);
  });
});
