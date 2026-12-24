import { type BrandId, PRODUCTS } from "@resana/ui/brand";

/** httpOnly cookie with the access token from "Sign in with Resana" (never readable by JS). */
export const SESSION_COOKIE = "tik_session";
/** The active organisation, sent to the API as X-Resana-Org. */
export const ORG_COOKIE = "tik_org";
/** Short-lived state of an OIDC login in flight (state, PKCE verifier, return path), signed. */
export const OIDC_COOKIE = "tik_oidc";

/** Refresh token of the sign-in (httpOnly, only sent to /api/auth): when the 15-minute access token is gone the panel renews it quietly. */
export const REFRESH_COOKIE = "tik_refresh";
/** How often the session was renewed in the last half minute (path /api/auth); stops a circle of redirects. */
export const RENEWALS_COOKIE = "tik_renewals";

export const PRODUCT = "tik" as const;

/** The product's brand art id; the unrendered template falls back to the Resana mark. */
const KNOWN: readonly string[] = PRODUCTS.map((p) => p.id);
export const BRAND_ID = (KNOWN.includes(PRODUCT) ? PRODUCT : "resana") as BrandId;
