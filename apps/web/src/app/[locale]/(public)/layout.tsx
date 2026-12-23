import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { ProductIcon } from "@resana/ui/product-icon";
import { ThemeToggle } from "@resana/ui/theme";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { BRAND_ID } from "@/lib/constants";

/** Pages a verifier opens without an account: a shared link and the paste-and-check page. No script needed to read. */
export default async function PublicLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("meta");
  return (
    <div className="mx-auto flex min-h-dvh max-w-3xl flex-col gap-6 px-4 py-6">
      <header className="flex items-center justify-between gap-3">
        <a href={locale === "en" ? "/en" : "/"} className="flex items-center gap-2 font-bold">
          <ProductIcon product={BRAND_ID} size={32} />
          {t("name")}
        </a>
        <div className="flex items-center gap-2">
          <LocaleSwitcher
            options={[
              { locale: "fa", href: "/" },
              { locale: "en", href: "/en" },
            ]}
          />
          <ThemeToggle />
        </div>
      </header>
      <main id="main" className="flex-1">
        <Suspense
          fallback={
            <p role="status" className="text-muted">
              …
            </p>
          }
        >
          {children}
        </Suspense>
      </main>
    </div>
  );
}
