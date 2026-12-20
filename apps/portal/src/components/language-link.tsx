"use client";

import { THEME_COOKIE, ThemeToggle } from "@resana/ui/theme";
import { Languages } from "lucide-react";
import { useLayoutEffect, useSyncExternalStore } from "react";
import { getPathname, usePathname } from "@/i18n/navigation";

function observeAddress(update: () => void) {
  window.addEventListener("hashchange", update);
  window.addEventListener("popstate", update);
  return () => {
    window.removeEventListener("hashchange", update);
    window.removeEventListener("popstate", update);
  };
}

function localSuffix() {
  return window.location.search + window.location.hash;
}

/** Keep invite tokens and repeated parameters intact, on this origin only. */
export function LanguageLink({ to, label }: { to: "fa" | "en"; label: string }) {
  const pathname = usePathname();
  // The server cannot see a fragment. An active path-only link would discard
  // it on a phone that displays the page before its scripts have arrived.
  const suffix = useSyncExternalStore<string | null>(observeAddress, localSuffix, () => null);
  const href = getPathname({ href: pathname, locale: to });

  useLayoutEffect(() => {
    // A streamed root can reapply server attributes after the first-paint script.
    const saved = document.cookie
      .split("; ")
      .find((pair) => pair.startsWith(THEME_COOKIE + "="))
      ?.split("=")[1];
    const light = saved === "light" || (saved === "system" && matchMedia("(prefers-color-scheme: light)").matches);
    document.documentElement.setAttribute("data-theme", light ? "light" : "dark");
  }, [pathname]);

  const className =
    "inline-flex min-h-11 min-w-11 items-center justify-center gap-2 rounded-control px-2 text-sm font-medium hover:bg-surface-2";
  return (
    <div className="portal-language flex items-center gap-2">
      {suffix === null ? (
        <>
          <span data-language-wait aria-disabled="true" className={className} lang="en" dir="ltr">
            <Languages aria-hidden className="size-4" />
            {label}
          </span>
          <noscript>
            <a className={className} href={href} lang="en" dir="ltr" hrefLang={to} referrerPolicy="no-referrer">
              {label}
            </a>
          </noscript>
        </>
      ) : (
        <>
          <ThemeToggle />
          <a
            href={href + suffix}
            onClick={(event) => event.currentTarget.setAttribute("href", href + localSuffix())}
            className={className}
            lang="en"
            dir="ltr"
            hrefLang={to}
            referrerPolicy="no-referrer"
          >
            <Languages aria-hidden className="size-4" />
            {label}
          </a>
        </>
      )}
    </div>
  );
}
