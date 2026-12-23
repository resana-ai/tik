import { verificationChecks, VerificationUnavailable } from "@/components/verification-status";
import { ProductFigure } from "@/components/product-figure";
import { ResultFilters } from "@/components/result-filters";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { verificationPackages } from "@/lib/verification-packages";
import { formatter } from "@/lib/format";
import { getMe } from "@/lib/session";
import { archivePackage } from "./actions";
import { PackageForm } from "./package-form";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "packages" });
  return { title: t("title") };
}

async function Packages() {
  const t = await getTranslations("packages");
  const k = await getTranslations("kinds");
  const locale = await getLocale();
  const f = formatter(locale);
  const me = await getMe();
  const active = await verificationChecks();
  const fa = locale !== "en";
  const packages = await verificationPackages(me);
  return (
    <>
      {me?.can_request && !active.length && <VerificationUnavailable locale={locale} />}
      <ResultFilters
        fa={fa}
        title={fa ? "انتخاب بستهٔ اعتبارسنجی" : "Find a verification package"}
        layout="grid"
        search={fa ? "نام بسته یا بررسی" : "Package or check"}
        labels={[fa ? "نوع بررسی" : "Check type", fa ? "منبع" : "Source", fa ? "زمان انجام" : "Turnaround"]}
        maximum={fa ? "سقف هزینه به تومان" : "Max fee (toman)"}
        order={fa ? ["کمترین هزینه", "بیشترین هزینه"] : ["Lowest fee", "Highest fee"]}
        rows={packages.map((p) => ({
          text: [p.name_fa, p.name_en].join(" "),
          amount: p.price.amount / 10,
          facets: [
            p.checks.map((check) => k(check.type as "identity")),
            p.custom ? t("custom") : fa ? "استاندارد" : "Standard",
            t("sla", { days: f.digits(p.sla_days) }),
          ],
        }))}
      >
        {packages.map((p) => (
          <li className="min-w-0 [overflow-wrap:anywhere]" key={p.id}>
            <Card className="flex h-full flex-col gap-3 p-5">
              <div className="flex items-start justify-between gap-2">
                <h2 className="text-lg font-semibold">{locale === "en" ? p.name_en : p.name_fa}</h2>
                {p.custom ? <Badge tone="info">{t("custom")}</Badge> : null}
              </div>
              <ul className="space-y-1 text-sm">
                {(p.checks as { type: string; count?: number; min_referees?: number }[]).map((c, i) => (
                  <li key={`${c.type}-${i}`}>
                    {k(c.type as "identity")}
                    {c.count && c.count > 1 ? ` × ${f.digits(c.count)}` : ""}
                    {c.min_referees ? ` (${t("referees", { count: f.digits(c.min_referees) })})` : ""}
                  </li>
                ))}
              </ul>
              <p className="mt-auto text-sm text-muted">
                {f.money(p.price)} · {t("sla", { days: f.digits(p.sla_days) })}
              </p>
              <div className="flex flex-wrap gap-2">
                {!me?.can_request ? null : p.checks.every((c) => active.includes(String(c.type))) ? (
                  <Button asChild size="sm">
                    <AppLink href={`/requests/new?package=${p.id}`}>{t("use")}</AppLink>
                  </Button>
                ) : (
                  <span className="text-sm text-muted">{fa ? "فعلاً در دسترس نیست" : "Currently unavailable"}</span>
                )}
                {p.custom && me?.can_manage_org ? (
                  <ActionButton
                    size="sm"
                    variant="ghost"
                    action={archivePackage}
                    fields={{ id: p.id }}
                    confirm={{
                      title: t("archiveTitle"),
                      description: t("archiveBody"),
                      label: t("archive"),
                      tone: "danger",
                    }}
                  >
                    {t("archive")}
                  </ActionButton>
                ) : null}
              </div>
            </Card>
          </li>
        ))}
      </ResultFilters>
      {me?.can_manage_org ? <PackageForm /> : null}
    </>
  );
}

async function PackageFigure() {
  const [me, checks] = await Promise.all([getMe(), verificationChecks()]);
  if (me?.can_request && checks.length > 0) return <ProductFigure panel links={["/requests", "/requests/new"]} />;
  const reader = me?.can_request || me?.relations.some((role) => role === "hiring_manager" || role === "viewer");
  return <ProductFigure panel links={[reader ? "/requests" : "/wallet", "/verify"]} />;
}

export default async function PackagesPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("packages");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <Suspense fallback={null}>
          <PackageFigure />
        </Suspense>
      </div>
      <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
        <Packages />
      </Suspense>
    </>
  );
}
