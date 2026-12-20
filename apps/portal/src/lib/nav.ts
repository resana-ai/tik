import "server-only";
import { getLocale } from "next-intl/server";
import { redirect } from "@/i18n/navigation";

type Query = Record<string, string | undefined>;

/** Where an action sends the person next: the same page with `?step=` or `?error=` saying what happened. */
export async function go(path: string, query: Query = {}): Promise<never> {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query)) if (value) params.set(key, value);
  const search = params.toString();
  return redirect({ href: search ? `${path}?${search}` : path, locale: await getLocale() });
}

/** Sign in, then come back to this very page. */
export async function signIn(returnTo: string): Promise<never> {
  const locale = await getLocale();
  const target = locale === "fa" ? returnTo : `/${locale}${returnTo}`;
  // the sign-in route is outside the locale tree
  const { redirect: plain } = await import("next/navigation");
  return plain(`/api/auth/login?returnTo=${encodeURIComponent(target)}`);
}

/** A link token or an id that goes into an API path: no slash, no dot, nothing but the characters we mint. */
export function safeId(value: FormDataEntryValue | null, min = 3): string {
  const text = typeof value === "string" ? value : "";
  if (!new RegExp(`^[A-Za-z0-9_-]{${min},200}$`).test(text)) throw new Error("invalid id");
  return text;
}
