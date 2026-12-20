import "server-only";
import { z } from "zod";

/** Server-side configuration, validated once. Values come from the Helm ConfigMap / ExternalSecret. */
const schema = z.object({
  /** Where this server reaches tik-api inside the cluster or the compose network. */
  API_INTERNAL_URL: z.url().default("http://localhost:8900"),
  /** This app's public address (the OIDC redirect and cookie security follow it). */
  APP_URL: z.url().default("http://localhost:3910"),
  /** The public address of the Tik panel, for the link back to the wallet. */
  WEB_URL: z.url().default("http://localhost:3900"),
  /** The official domain shown on every page so a person can tell Tik from a copy of it. */
  OFFICIAL_DOMAIN: z.string().default(() => new URL(process.env.APP_URL ?? "https://tik.resana.ai").host),
  /** Resana Core's issuer: sign-in discovery and token verification. */
  OIDC_ISSUER: z.url().default("http://core.localhost:8080"),
  /** Issuer as the browser sees it, when it differs from the in-cluster address. */
  OIDC_PUBLIC_ISSUER: z.url().optional(),
  /** The public PKCE client this app is registered as in Core. */
  OIDC_CLIENT_ID: z.string().default("tik-portal"),
  /** Scopes the sign-in asks Core for; the staff scope is only ever granted to staff. */
  OIDC_SCOPES: z
    .string()
    .default("openid profile tik.requests:read tik.consents:write tik.checks:write tik.credentials:read"),
  /** Signs the short-lived cookies of a login in flight; at least 32 characters, from Vault. */
  SESSION_SECRET: z.string().min(32).default("dev-only-session-secret-change-me-000000"),
});

export type Env = z.infer<typeof schema>;

let cached: Env | undefined;

/** What a real deployment must not run with. The image sets ENVIRONMENT=production. */
function unsafe(value: z.infer<typeof schema>): string[] {
  if (process.env.NEXT_PHASE === "phase-production-build") return []; // an image is built without secrets
  const https = value.APP_URL.startsWith("https://");
  if (process.env.ENVIRONMENT !== "production" && !https) return [];
  return [
    ...(/^(dev-only|change-me)/.test(value.SESSION_SECRET) ? ["SESSION_SECRET must be your own secret"] : []),
    ...(https ? [] : ["APP_URL must be an https address"]),
  ];
}

export function env(): Env {
  if (cached) return cached;
  const value = schema.parse(process.env);
  const wrong = unsafe(value);
  if (wrong.length) throw new Error(`This server does not start: ${wrong.join("; ")}`);
  cached = value;
  return cached;
}
