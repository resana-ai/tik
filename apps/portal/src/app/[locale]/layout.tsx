import "@resana/ui/fonts.css";
import "@/styles/globals.css";
import { UIProvider } from "@resana/ui/provider";
import { themeScript } from "@resana/ui/theme";
import type { Metadata, Viewport } from "next";
import { headers } from "next/headers";
import { notFound } from "next/navigation";
import { hasLocale, NextIntlClientProvider } from "next-intl";
import { getMessages, getTranslations, setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { Chrome } from "@/components/chrome";
import { routing } from "@/i18n/routing";
import { NATIVE_FORM_HEADER, PRODUCT } from "@/lib/constants";

export function generateStaticParams() {
  return routing.locales.map((locale) => ({ locale }));
}

export async function generateMetadata({ params }: { params: Promise<{ locale: string }> }): Promise<Metadata> {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "meta" });
  return {
    title: { default: t("title"), template: `%s · ${t("name")}` },
    description: t("description"),
    applicationName: t("name"),
    icons: { icon: "/icon.svg", apple: "/apple-touch-icon.png" },
    manifest: "/manifest.webmanifest",
    // a link with a token in it is never indexed or sent on to other sites
    robots: { index: false, follow: false },
  };
}

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  viewportFit: "cover",
  themeColor: "#090909",
};

export default async function LocaleLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  if (!hasLocale(routing.locales, locale)) notFound();
  setRequestLocale(locale);
  const messages = await getMessages();
  const nativeForm = (await headers()).get(NATIVE_FORM_HEADER) === "1";
  // only what the few client components read goes to the browser: the portal must stay light on 3G
  const client = {
    photo: (messages as Record<string, unknown>).photo,
    offline: (messages as Record<string, unknown>).offline,
  };
  return (
    <html
      lang={locale}
      dir={locale === "fa" ? "rtl" : "ltr"}
      data-product={PRODUCT}
      data-theme="dark"
      suppressHydrationWarning
    >
      <head>
        {/* Native form navigations suppress Origin under no-referrer. Keep the
            normal origin check and send only the public origin in this mode. */}
        {nativeForm && (
          <noscript dangerouslySetInnerHTML={{ __html: '<meta name="referrer" content="strict-origin">' }} />
        )}
      </head>
      <body className="min-h-dvh bg-bg font-sans text-fg antialiased">
        {/* Run before the content paints without competing with streamed head metadata. */}
        <script dangerouslySetInnerHTML={{ __html: themeScript }} />
        <NextIntlClientProvider messages={client}>
          <UIProvider locale={locale}>
            <Chrome>{children}</Chrome>
          </UIProvider>
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
