// @vitest-environment node
import { NextRequest } from "next/server";
import { expect, it } from "vitest";
import { FLOW_COOKIE, OIDC_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";
import { POST } from "./route";

function logout(cookie: string, origin = new URL(env().APP_URL).origin) {
  return POST(
    new NextRequest(new URL("/api/auth/logout?next=https://invalid.test", env().APP_URL), {
      method: "POST",
      headers: { origin, cookie },
    }),
  );
}

it("clears a guest flow locally and leaves sibling cookies untouched", async () => {
  const response = await logout(FLOW_COOKIE + "=open; sibling=active");
  expect(response.status).toBe(303);
  expect(response.headers.get("location")).toBe(new URL("/", env().APP_URL).href);
  expect(response.cookies.has("sibling")).toBe(false);
  expect(response.cookies.get(FLOW_COOKIE)?.value).toBe("");
});

it("ends the Core session for an authenticated candidate using the registered callback", async () => {
  const response = await logout(SESSION_COOKIE + "=active");
  const destination = new URL(response.headers.get("location")!);
  expect(destination.origin).toBe(new URL(env().OIDC_PUBLIC_ISSUER ?? env().OIDC_ISSUER).origin);
  expect(destination.pathname).toBe("/oauth/logout");
  expect(destination.searchParams.get("client_id")).toBe(env().OIDC_CLIENT_ID);
  expect(destination.searchParams.get("post_logout_redirect_uri")).toBe(env().APP_URL);
  expect(response.cookies.get(SESSION_COOKIE)?.value).toBe("");
  expect(response.cookies.get(OIDC_COOKIE)?.path).toBe("/api/auth");
});

it.each(["https://invalid.test", "null"])(
  "rejects an untrusted sign-out origin %s without clearing anything",
  async (origin) => {
    const response = await logout(SESSION_COOKIE + "=active", origin);
    expect(response.status).toBe(403);
    expect(response.cookies.getAll()).toHaveLength(0);
  },
);
