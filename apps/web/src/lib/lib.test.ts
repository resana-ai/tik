import { describe, expect, it } from "vitest";
import { flag, int, latin, list, pathId, rials, text } from "./form";
import { formatter } from "./format";
import { randomToken, safeReturnTo, seal, unseal } from "./oidc";
import { keepInternal } from "./keep-internal";

describe("form reading", () => {
  const form = (entries: Record<string, string | string[]>) => {
    const data = new FormData();
    for (const [k, v] of Object.entries(entries)) for (const item of Array.isArray(v) ? v : [v]) data.append(k, item);
    return data;
  };

  it("trims text and treats an empty field as missing", () => {
    expect(text(form({ a: "  سلام  " }), "a")).toBe("سلام");
    expect(text(form({ a: "   " }), "a")).toBeUndefined();
    expect(text(form({}), "a")).toBeUndefined();
  });

  it("reads Persian digits and separators as numbers", () => {
    expect(latin("۱٬۲۳۴")).toBe("1234");
    expect(int(form({ n: "۱۲۰" }), "n")).toBe(120);
    expect(int(form({ n: "abc" }), "n")).toBeUndefined();
    expect(rials(form({ n: "۹۰۰" }), "n")).toBe(9000);
  });

  it("reads checkboxes and repeated fields", () => {
    expect(flag(form({ on: "on" }), "on")).toBe(true);
    expect(flag(form({}), "on")).toBe(false);
    expect(list(form({ c: ["identity", "", "degree"] }), "c")).toEqual(["identity", "degree"]);
  });

  it("lets only mint-shaped ids into an API path", () => {
    expect(pathId(form({ id: "chk_01JA5M3K9A" }), "id")).toBe("chk_01JA5M3K9A");
    expect(() => pathId(form({ id: "../admin" }), "id")).toThrow();
    expect(() => pathId(form({ id: "a/b" }), "id")).toThrow();
  });
});

describe("formatting", () => {
  it("writes Persian digits and Jalali dates for fa, Latin digits for en", () => {
    const fa = formatter("fa");
    const en = formatter("en");
    expect(fa.digits(2026)).toBe("۲۰۲۶");
    expect(en.digits(2026)).toBe("2026");
    expect(fa.date("2026-11-01T06:30:00Z")).toMatch(/۱۴۰۵/);
    expect(en.date("2026-11-01T06:30:00Z")).toBe("Aban 10, 1405 AP"); // English keeps the Jalali calendar of an Iranian product
    expect(fa.date(null)).toBe("—");
    expect(fa.list(["الف", null, "ب"])).toBe("الف، ب");
  });

  it("shows money in Toman from integer rials", () => {
    expect(formatter("fa").money({ amount: 9_900_000 })).toContain("۹۹۰");
    expect(formatter("fa").money(null)).toBe("—");
  });
});

describe("sign-in helpers", () => {
  it("accepts only same-origin relative return paths", () => {
    expect(safeReturnTo("/requests/vrq_1?x=1")).toBe("/requests/vrq_1?x=1");
    expect(safeReturnTo("//evil.example")).toBe("/wallet");
    expect(safeReturnTo("https://evil.example")).toBe("/wallet");
    expect(safeReturnTo("/\\evil")).toBe("/wallet");
    expect(safeReturnTo(null)).toBe("/wallet");
  });

  it("signs a cookie value and refuses a changed one", async () => {
    const sealed = await seal({ state: "s", returnTo: "/wallet" });
    expect(await unseal<{ state: string }>(sealed)).toEqual({ state: "s", returnTo: "/wallet" });
    const [payload, signature] = sealed.split(".");
    const forged = `${Buffer.from(JSON.stringify({ state: "x" })).toString("base64url")}.${signature}`;
    expect(await unseal(forged)).toBeNull();
    expect(await unseal(`${payload}.`)).toBeNull();
    expect(await unseal(undefined)).toBeNull();
  });

  it("makes long unguessable tokens", () => {
    expect(randomToken(32)).toHaveLength(43);
    expect(randomToken()).not.toBe(randomToken());
  });
});

describe("keepInternal", () => {
  it("points a rewrite at the server's own origin", () => {
    const request = { url: "http://0.0.0.0:3000/fa", nextUrl: { origin: "http://0.0.0.0:3000" } } as never;
    const response = { headers: new Headers({ "x-middleware-rewrite": "http://0.0.0.0:3000/fa/wallet" }) } as never;
    expect(keepInternal(response, request).headers.get("x-middleware-rewrite")).toBe("http://0.0.0.0:3000/fa/wallet");
  });
});
