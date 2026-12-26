import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

const DISCOVERY = {
  authorization_endpoint: "http://oidc:8080/resana/authorize",
  token_endpoint: "http://oidc:8080/resana/token",
  end_session_endpoint: "http://oidc:8080/resana/endsession",
};

function cookieValue(response: Response, name: string): string | undefined {
  const header = response.headers.getSetCookie().find((c) => c.startsWith(`${name}=`));
  return header?.split(";")[0]?.slice(name.length + 1);
}

describe("Sign in with Resana (BFF)", () => {
  beforeEach(() => {
    vi.resetModules();
    vi.stubEnv("APP_URL", "http://localhost:3000");
    vi.stubEnv("OIDC_ISSUER", "http://oidc:8080/resana");
    vi.stubEnv("OIDC_PUBLIC_ISSUER", "http://localhost:8080/resana");
    vi.stubEnv("OIDC_CLIENT_ID", "tik-web");
    vi.stubEnv("OIDC_CLIENT_SECRET", "secret");
    vi.stubEnv("SESSION_SECRET", "test-session-secret-test-session-secret");
  });
  afterEach(() => {
    vi.unstubAllEnvs();
    vi.unstubAllGlobals();
  });

  it("runs the PKCE flow end to end and sets an httpOnly session", async () => {
    const fetchMock = vi.fn(async (url: string | URL, init?: RequestInit) => {
      if (String(url).endsWith("/.well-known/openid-configuration")) return Response.json(DISCOVERY);
      if (String(url).endsWith("/v1/me")) {
        expect(new Headers(init?.headers).get("authorization")).toBe("Bearer access-123");
        return Response.json({ org_id: "org_first", orgs: [{ id: "org_first" }, { id: "org_demo" }] });
      }
      expect(String(url)).toBe(DISCOVERY.token_endpoint);
      const body = new URLSearchParams(String(init?.body));
      expect(body.get("grant_type")).toBe("authorization_code");
      expect(body.get("code_verifier")).toMatch(/^[\w-]{64}$/);
      expect(body.get("client_secret")).toBe("secret");
      return Response.json({ access_token: "access-123", expires_in: 900 });
    });
    vi.stubGlobal("fetch", fetchMock);
    const { GET: login } = await import("./login/route");
    const { GET: callback } = await import("./callback/route");

    const start = await login(new NextRequest("http://localhost:3000/api/auth/login?returnTo=/wallet/x"));
    const authorize = new URL(start.headers.get("location") ?? "");
    expect(authorize.origin).toBe("http://localhost:8080");
    expect(authorize.searchParams.get("code_challenge_method")).toBe("S256");
    expect(authorize.searchParams.get("redirect_uri")).toBe("http://localhost:3000/api/auth/callback");
    const pending = cookieValue(start, "tik_oidc");
    expect(pending).toBeTruthy();

    const state = authorize.searchParams.get("state") ?? "";
    const done = await callback(
      new NextRequest(`http://localhost:3000/api/auth/callback?code=c1&state=${state}`, {
        headers: { cookie: `tik_oidc=${pending}; tik_org=org_demo` },
      }),
    );
    expect(done.headers.get("location")).toBe("http://localhost:3000/wallet/x");
    expect(cookieValue(done, "tik_session")).toBe("access-123");
    expect(cookieValue(done, "tik_org")).toBe("org_demo");
    expect(done.headers.getSetCookie().find((c) => c.startsWith("tik_session="))).toMatch(/HttpOnly/i);
  });

  it("rejects a callback with a forged state", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json(DISCOVERY)),
    );
    const { GET: callback } = await import("./callback/route");
    const { seal } = await import("@/lib/oidc");
    const pending = await seal({ state: "real", verifier: "v", returnTo: "/wallet" });
    const response = await callback(
      new NextRequest("http://localhost:3000/api/auth/callback?code=c1&state=forged", {
        headers: { cookie: `tik_oidc=${pending}` },
      }),
    );
    expect(response.headers.get("location")).toBe("http://localhost:3000/?auth=failed");
  });

  it("fails closed when the token exchange fails", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async (url: string | URL) =>
        String(url).includes("well-known") ? Response.json(DISCOVERY) : new Response("no", { status: 400 }),
      ),
    );
    const { GET: callback } = await import("./callback/route");
    const { seal } = await import("@/lib/oidc");
    const pending = await seal({ state: "s", verifier: "v", returnTo: "/wallet" });
    const response = await callback(
      new NextRequest("http://localhost:3000/api/auth/callback?code=c1&state=s", {
        headers: { cookie: `tik_oidc=${pending}` },
      }),
    );
    expect(response.headers.get("location")).toBe("http://localhost:3000/?auth=failed");
  });

  it("signs out through the identity provider", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => Response.json(DISCOVERY)),
    );
    const { POST: logout } = await import("./logout/route");
    const response = await logout(new NextRequest("http://localhost:3000/api/auth/logout", { method: "POST" }));
    expect(response.status).toBe(303);
    expect(response.headers.get("location")).toContain("http://localhost:8080/resana/endsession");
    expect(cookieValue(response, "tik_session")).toBe("");
  });

  it("still signs out locally when discovery is down", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn(async () => new Response("down", { status: 503 })),
    );
    const { POST: logout } = await import("./logout/route");
    const response = await logout(new NextRequest("http://localhost:3000/api/auth/logout", { method: "POST" }));
    expect(response.headers.get("location")).toBe("http://localhost:3000/");
  });
});

describe("small route handlers", () => {
  it("reports health", async () => {
    const { GET } = await import("../healthz/route");
    expect(await GET().json()).toEqual({ status: "ok" });
  });

  it("accepts valid web vitals and ignores junk", async () => {
    const log = vi.spyOn(console, "log").mockImplementation(() => {});
    const { POST } = await import("../vitals/route");
    const ok = await POST(
      new Request("http://x/api/vitals", {
        method: "POST",
        body: JSON.stringify({ name: "LCP", value: 1200, route: "/" }),
      }),
    );
    expect(ok.status).toBe(204);
    expect(log).toHaveBeenCalledOnce();
    await POST(new Request("http://x/api/vitals", { method: "POST", body: "nope" }));
    expect(log).toHaveBeenCalledOnce();
    log.mockRestore();
  });
});
