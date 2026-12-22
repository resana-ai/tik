import GuideArt from "@/components/guide-art";
import { FeatureMenu } from "@/components/feature-menu";
import { ProductGuide } from "@/components/product-guide";
import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { ThemeToggle } from "@resana/ui/theme";
import { Brand } from "@/components/brand";
import { SignInNotice } from "@/components/sign-in-notice";
import { ProductFigure } from "@/components/product-figure";
import { Button } from "@resana/ui/button";
import { ArrowLeft, BadgeCheck, FileCheck2, ShieldCheck, Users } from "lucide-react";
import { getTranslations, setRequestLocale } from "next-intl/server";

/** Public landing: what Tik checks, for whom, and the ways in (employer panel, my wallet, a share link). */
export default async function Home({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("home");
  const points = [
    { icon: <BadgeCheck aria-hidden />, title: t("p1Title"), body: t("p1Body") },
    { icon: <Users aria-hidden />, title: t("p2Title"), body: t("p2Body") },
    { icon: <FileCheck2 aria-hidden />, title: t("p3Title"), body: t("p3Body") },
    { icon: <ShieldCheck aria-hidden />, title: t("p4Title"), body: t("p4Body") },
  ];
  return (
    <main id="main" className="mx-auto min-h-dvh max-w-6xl px-5 pb-10">
      <header className="landing-top">
        <div className="flex items-center gap-3">
          <Brand />
        </div>
        <FeatureMenu />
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
      <SignInNotice fa={locale === "fa"} />
      <section className="product-hero">
        <div className="product-copy">
          <h1 className="tracking-display text-balance text-4xl font-bold sm:text-5xl">
            {locale === "fa" ? "تأیید مدارک، با اجازهٔ شما" : "Verify your credentials on your terms"}
          </h1>
          <p className="max-w-prose text-pretty text-lg text-muted">{t("subtitle")}</p>
          <div className="flex flex-wrap gap-3">
            <Button asChild size="lg">
              {/* a full page load: the route handler redirects to "Sign in with Resana" */}
              <a href={`/api/auth/login?returnTo=${locale === "en" ? "/en" : ""}/requests`}>
                {t("employer")}
                <ArrowLeft aria-hidden className="ltr:rotate-180" />
              </a>
            </Button>
            <Button asChild size="lg" variant="outline">
              <a href={`/api/auth/login?returnTo=${locale === "en" ? "/en" : ""}/wallet`}>{t("wallet")}</a>
            </Button>
            <Button asChild size="lg" variant="ghost">
              <a href={locale === "en" ? "/en/verify" : "/verify"}>
                <BadgeCheck aria-hidden /> {t("verify")}
              </a>
            </Button>
          </div>
        </div>
        <ProductFigure />
      </section>
      <ProductGuide fa={locale === "fa"} />
      <ul className="grid w-full gap-6 border-t border-line pt-8 sm:grid-cols-2 lg:grid-cols-4">
        {points.map((point) => (
          <li key={point.title} className="grid content-start gap-3">
            <span className="mt-0.5 text-product-fg">{point.icon}</span>
            <div>
              <h2 className="font-semibold">{point.title}</h2>
              <p className="mt-1 text-sm text-muted">{point.body}</p>
            </div>
          </li>
        ))}
      </ul>
      <p className="mt-10 text-sm text-muted">{t("honesty")}</p>
      <GuideArt locale={locale === "fa" ? "fa" : "en"} />
    </main>
  );
}
