// @vitest-environment node
import "next/dist/server/node-environment-baseline";
import { adapter } from "next/dist/server/web/adapter";
import { getRelativeURL } from "next/dist/shared/lib/router/utils/relativize-url";
import { afterEach, expect, it, vi } from "vitest";
import { NextRequest } from "next/server";
import config from "../next.config";
import { FLOW_COOKIE, NATIVE_FORM_HEADER, SESSION_COOKIE } from "./lib/constants";
import proxy from "./proxy";

afterEach(() => {
  vi.unstubAllEnvs();
});

it.each([
  ["/", "", "0"],
  ["/en/privacy", "", "0"],
  ["/privacy?next=/c/sample-invitation", "", "0"],
  ["/c/sample-invitation", "", "1"],
  ["/en/c/sample-invitation/references", "", "1"],
  ["/en/r/sample-invitation", "", "1"],
  ["/e/sample-invitation", "", "1"],
  ["/en/privacy", SESSION_COOKIE, "1"],
  ["/", FLOW_COOKIE, "1"],
])("renders native POST metadata only for invitation and sign-out pages (%s %s)", (path, cookie, hint) => {
  const r = new NextRequest("https://portal.example.test" + path, {
    headers: { cookie: cookie ? cookie + "=active" : "", [NATIVE_FORM_HEADER]: hint === "1" ? "0" : "1" },
  });
  const response = proxy(r);
  expect(r.headers.get(NATIVE_FORM_HEADER)).toBe(hint);
  expect(response.headers.get(NATIVE_FORM_HEADER)).toBeNull();
});

it("keeps the no-referrer response header for all routes", async () => {
  const headers = await config.headers!();
  expect(headers.find((h) => h.source === "/:path*")?.headers).toContainEqual({
    key: "Referrer-Policy",
    value: "no-referrer",
  });
});

it.each(["127.0.0.1", "[::1]", "localhost", "0.0.0.0"])("keeps locale routing internal on %s", async (host) => {
  // Mirror the build-time flag consumed by the Next.js adapter.
  vi.stubEnv("__NEXT_NO_MIDDLEWARE_URL_NORMALIZE", config.skipProxyUrlNormalize ? "1" : undefined);
  async function route(path: string) {
    const url = `http://${host}:3000${path}`;
    const { response, waitUntil } = await adapter({
      page: "/proxy",
      handler: async (request) => proxy(request),
      request: {
        method: "GET",
        url,
        headers: {
          host: "product.example.test",
          ...(path.includes("_rsc=") && { rsc: "1" }),
        },
        signal: new AbortController().signal,
      },
    });
    await waitUntil;
    const target = response.headers.get("x-middleware-rewrite") ?? response.headers.get("location");
    return target ? getRelativeURL(target, url) : null;
  }

  expect(await route("/privacy?q=abc")).toBe("/fa/privacy?q=abc");
  expect(await route("/privacy?_rsc=demo")).toBe("/fa/privacy?_rsc=demo");
  expect(await route("/fa/privacy?q=abc")).toBe("/privacy?q=abc");
  expect(await route("/en/privacy")).toBeNull();
});
