import "server-only";
import type { cookies } from "next/headers";
import { FLOW_COOKIE, OIDC_COOKIE, SESSION_COOKIE } from "./constants";
import { env } from "./env";

/** Only a signed-in candidate can end a Core session. Never take a callback
 * address from the request or include a private invitation in the redirect. */
export function logoutTarget(origin: string | null, signedIn: boolean): URL | null {
  const { APP_URL, OIDC_PUBLIC_ISSUER, OIDC_ISSUER, OIDC_CLIENT_ID } = env();
  if (origin && origin !== new URL(APP_URL).origin) return null;
  if (!signedIn) return new URL("/", APP_URL);
  const target = new URL("/oauth/logout", OIDC_PUBLIC_ISSUER ?? OIDC_ISSUER);
  target.searchParams.set("client_id", OIDC_CLIENT_ID);
  target.searchParams.set("post_logout_redirect_uri", APP_URL);
  return target;
}

export function clearPortalCookies(jar: Pick<Awaited<ReturnType<typeof cookies>>, "delete">) {
  jar.delete(SESSION_COOKIE);
  jar.delete({ name: OIDC_COOKIE, path: "/api/auth" });
  jar.delete(FLOW_COOKIE);
}
