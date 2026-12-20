import "server-only";
import { cookies } from "next/headers";
import { FLOW_COOKIE } from "./constants";
import { env } from "./env";
import { seal, unseal } from "./oidc";

const lifetimeSeconds = 600;
const outcomes = ["consent", "declineSelected", "declined", "revoked", "fulfilled"] as const;
type Outcome = (typeof outcomes)[number];

/**
 * A step that needs a one-time code is two requests: send the code, then check it. What the first
 * request decided (the code's id, the chosen checks) is kept in a signed cookie for ten minutes,
 * so the forms work without any script in the browser.
 */
export interface Flow {
  kind: string;
  /** What the form is about: a token or id; a stale cookie for another subject is ignored. */
  subject: string;
  challenge_id?: string;
  destination_masked?: string;
  data?: Record<string, unknown>;
}

export async function saveFlow(flow: Flow): Promise<void> {
  (await cookies()).set(FLOW_COOKIE, await seal(flow), {
    httpOnly: true,
    secure: env().APP_URL.startsWith("https://"),
    sameSite: "lax",
    path: "/",
    maxAge: lifetimeSeconds,
  });
}

export async function readFlow(kind: string, subject: string): Promise<Flow | null> {
  const flow = await unseal<Flow>((await cookies()).get(FLOW_COOKIE)?.value);
  if (!flow || flow.kind !== kind || flow.subject !== subject) return null;
  if (kind === "credential" && (typeof flow.data?.expires !== "number" || flow.data.expires <= Date.now())) return null;
  return flow;
}

/** The URL only selects a message. The signed receipt proves that this
 * invitation actually completed that operation within the cookie lifetime. */
export async function saveReceipt(subject: string, done: Outcome) {
  await saveFlow({ kind: "receipt", subject, data: { done, expires: Date.now() + lifetimeSeconds * 1000 } });
}

export async function confirmedReceipt(subject: string, requested?: string) {
  const done = outcomes.find((outcome) => requested === outcome);
  if (!done) return undefined;
  const { data } = (await readFlow("receipt", subject)) ?? {};
  return data?.done === done && typeof data.expires === "number" && data.expires > Date.now() ? done : undefined;
}

export async function clearFlow(): Promise<void> {
  (await cookies()).delete(FLOW_COOKIE);
}
