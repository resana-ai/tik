import { LogOut } from "lucide-react";
import { cookies, headers } from "next/headers";
import { notFound, redirect } from "next/navigation";
import { ProductIcon } from "@resana/ui/product-icon";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";
import { LanguageLink } from "@/components/language-link";
import { Link } from "@/i18n/navigation";
import { BRAND_ID, FLOW_COOKIE, SESSION_COOKIE } from "@/lib/constants";
import { env } from "@/lib/env";
import { clearPortalCookies, logoutTarget } from "@/lib/logout";

async function endSession() {
  "use server";
  const jar = await cookies();
  const origin = (await headers()).get("origin");
  if (!origin) notFound();
  const target = logoutTarget(origin, Boolean(jar.get(SESSION_COOKIE)?.value));
  if (!target) notFound();
  clearPortalCookies(jar);
  redirect(target.href);
}

async function SignOut({ fa }: { fa: boolean }) {
  const jar = await cookies();
  if (!jar.has(SESSION_COOKIE) && !jar.has(FLOW_COOKIE)) return null;
  return (
    <form action={endSession}>
      <button
        type="submit"
        className="inline-flex min-h-11 items-center gap-2 rounded-control px-2 text-sm font-medium text-fg hover:bg-surface-2"
      >
        <LogOut aria-hidden className="size-4" />
        {jar.has(SESSION_COOKIE)
          ? fa
            ? "خروج از تیک و رسانا"
            : "Sign out of Tik and Resana"
          : fa
            ? "خروج از درگاه تیک"
            : "Sign out of the Tik portal"}
      </button>
    </form>
  );
}

/** The frame of every page: who we are, the official address (so a copy of this page is easy to tell), the language. */
export async function Chrome({ children }: { children: ReactNode }) {
  const t = await getTranslations("shell");
  const locale = await getLocale();
  const fa = locale === "fa";
  const other = fa ? "en" : "fa";
  return (
    <div className="mx-auto flex min-h-dvh max-w-xl flex-col gap-5 px-4 pb-10 pt-4">
      <a href="#main" className="sr-only focus:not-sr-only focus:rounded-control focus:bg-surface focus:p-2">
        {t("skip")}
      </a>
      <header className="flex items-center justify-between gap-3">
        <Link href="/" className="flex min-h-11 items-center gap-2 text-lg font-bold">
          <ProductIcon product={BRAND_ID} size={32} />
          {t("name")}
        </Link>
        <LanguageLink to={other} label={t("otherLanguage")} />
      </header>
      <main id="main" className="flex-1 space-y-5">
        {children}
      </main>
      <footer className="space-y-1 border-t border-line pt-4 text-xs text-muted">
        <p>
          {t("official")}{" "}
          <bdi dir="ltr" className="font-mono">
            {env().OFFICIAL_DOMAIN}
          </bdi>
          . {t("officialNote")}
        </p>
        <p>
          <Link href="/privacy" className="underline">
            {t("privacy")}
          </Link>
        </p>
        <SignOut fa={fa} />
      </footer>
    </div>
  );
}
