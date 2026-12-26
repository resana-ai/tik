import { expect, type Page } from "@playwright/test";

export const API = process.env.API_URL ?? "http://localhost:8900";
export const PORTAL = process.env.PORTAL_URL ?? "http://localhost:3910";
export const WEB = process.env.BASE_URL ?? "http://localhost:3900";
export const CODE = "123456"; // every one-time code of the e2e profile (the stand-in for Core)

/** The mock "Sign in with Resana" of the e2e profile offers one button per persona. */
export async function signIn(page: Page, persona: string, app: string, path: string) {
  await page.goto(`${app}/api/auth/login?returnTo=${encodeURIComponent(path)}`);
  await page.getByRole("button", { name: new RegExp(persona) }).click();
  await page.waitForURL(`${app}${path}`);
}

export interface Sent {
  channel: string;
  to: string;
  body: string;
}

/** What the stand-in for Core was asked to send: the role Mailpit plays on the shared stack. */
export async function outbox(): Promise<Sent[]> {
  const response = await fetch(`${API}/dev/outbox`);
  expect(response.ok).toBeTruthy();
  return (await response.json()) as Sent[];
}

/** The link in the newest message to a contact that holds this marker (`/c/`, `/r/`, `/e/`). */
export async function linkTo(marker: "/c/" | "/r/" | "/e/", after = 0): Promise<string> {
  await expect
    .poll(async () => (await outbox()).slice(after).some((m) => m.body.includes(marker)), { timeout: 20_000 })
    .toBeTruthy();
  const messages = (await outbox()).slice(after).filter((m) => m.body.includes(marker));
  const match = /https?:\/\/\S+/.exec(
    messages.at(-1)?.body.split(marker)[0] + marker + (messages.at(-1)?.body.split(marker)[1] ?? "").split(/\s/)[0],
  );
  const url = match?.[0] ?? "";
  return url.replace(/^https?:\/\/[^/]+/, "");
}

export async function sentCount(): Promise<number> {
  return (await outbox()).length;
}

export async function typeCode(page: Page) {
  await page.getByLabel(/کد یک‌بارمصرف|One-time code/).fill(CODE);
}
