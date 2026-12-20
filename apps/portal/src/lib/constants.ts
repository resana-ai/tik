import { type BrandId, PRODUCTS } from "@resana/ui/brand";

/** Access token of the signed-in candidate. The portal and the web app share a host name locally, so the names differ. */
export const SESSION_COOKIE = "tik_portal_session";
/** State of an OIDC login in flight (state, PKCE verifier, return path), signed. */
export const OIDC_COOKIE = "tik_portal_oidc";
/** A form in two steps (send a code, then confirm it) keeps what the first step decided here, signed, for ten minutes. */
export const FLOW_COOKIE = "tik_portal_flow";
/** A rendering hint only. Never use it for authentication or origin checks. */
export const NATIVE_FORM_HEADER = "x-tik-native-form";

export const PRODUCT = "tik" as const;

const KNOWN: readonly string[] = PRODUCTS.map((p) => p.id);
export const BRAND_ID = (KNOWN.includes(PRODUCT) ? PRODUCT : "resana") as BrandId;
