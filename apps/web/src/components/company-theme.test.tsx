import { afterEach, describe, expect, it, vi } from "vitest";
import { CompanyTheme, coreBase, loadAppearance, themeCss } from "@/components/company-theme";

const LIGHT = {
  accent: "#0F766E",
  accent_strong: "#0F766E",
  accent_fg: "#0F766E",
  accent_soft: "rgb(15 118 110 / 0.12)",
  on_accent: "#FFFFFF",
};
const DARK = { ...LIGHT, accent: "#2DD4BF", accent_fg: "#5EEAD4", accent_soft: "rgb(15 118 110 / 0.16)" };
const BRANDED = { apply_brand: true, tokens: { light: LIGHT, dark: DARK } };

describe("CompanyTheme", () => {
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("turns the company's brand into this product's accent in light and dark", () => {
    const css = themeCss(BRANDED, "product");
    expect(css).toContain("--product-strong:#0F766E");
    expect(css).toContain(':root:root:root[data-theme="dark"]{');
    expect(css).toContain("#5EEAD4");
  });

  it("stays out of the way unless the company asked for it", () => {
    expect(themeCss(null, "product")).toBeNull();
    expect(themeCss({ apply_brand: false, tokens: BRANDED.tokens }, "product")).toBeNull();
    expect(themeCss({ apply_brand: true, tokens: null }, "product")).toBeNull();
  });

  it("refuses anything that is not a plain color", () => {
    const hostile = { apply_brand: true, tokens: { light: { ...LIGHT, accent: "red}body{display:none" }, dark: DARK } };
    expect(themeCss(hostile, "product")).toBeNull();
    expect(
      themeCss({ apply_brand: true, tokens: { light: LIGHT, dark: { ...DARK, on_accent: "url(x)" } } }, "product"),
    ).toBeNull();
  });

  it("asks Core for the appearance and renders a style tag", async () => {
    vi.stubEnv("RESANA_CORE_URL", "http://core.example.com/");
    const fetcher = vi.fn().mockResolvedValue(new Response(JSON.stringify(BRANDED), { status: 200 }));
    vi.stubGlobal("fetch", fetcher);
    expect(coreBase()).toBe("http://core.example.com");
    const element = await CompanyTheme({ orgId: "org_1", kind: "product" });
    expect(fetcher.mock.calls[0]?.[0]).toBe("http://core.example.com/platform/v1/public/orgs/org_1/appearance");
    expect(element?.props.children).toContain("#0F766E");
  });

  it("renders nothing when Core is away or the id looks wrong", async () => {
    vi.stubEnv("RESANA_CORE_URL", "http://core.example.com");
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new Error("down")));
    expect(await loadAppearance("org_1")).toBeNull();
    expect(await loadAppearance("../admin")).toBeNull();
    expect(await CompanyTheme({ orgId: null })).toBeNull();
    vi.stubEnv("RESANA_CORE_URL", "");
    vi.stubEnv("OIDC_INTERNAL_URL", "");
    vi.stubEnv("PLATFORM_INTERNAL_URL", "");
    vi.stubEnv("OIDC_ISSUER", "");
    expect(coreBase()).toBeNull();
  });
});
