import { verificationChecks, VerificationUnavailable } from "@/components/verification-status";
import { ProductFigure } from "@/components/product-figure";
import { Alert } from "@resana/ui/alert";
import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { AppLink } from "@/components/app-link";
import { verificationPackages } from "@/lib/verification-packages";
import { getMe } from "@/lib/session";
import { formatter } from "@/lib/format";
import { NewRequestForm } from "./new-request-form";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<{ package?: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "newRequest" });
  return { title: t("title") };
}

export default async function NewRequestPage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("newRequest");
  const me = await getMe();
  if (!me?.can_request) {
    const fa = locale === "fa";
    const reader = me?.relations?.some((role) => role === "hiring_manager" || role === "viewer");
    return (
      <div className="space-y-4">
        <PageHeader title={t("title")} />
        <Alert tone="info">
          {fa
            ? "برای شروع بررسی، از مسئول جذب سازمان کمک بخواهید."
            : "Ask your organisation’s recruiter to start a check."}
        </Alert>
        <AppLink className="inline-flex min-h-11 items-center underline" href={reader ? "/requests" : "/wallet"}>
          {reader ? (fa ? "درخواست‌های مجاز" : "View assigned requests") : fa ? "کیف مدارک" : "My wallet"}
        </AppLink>
      </div>
    );
  }
  const active = await verificationChecks();
  if (!active.length) return <VerificationUnavailable locale={locale} />;
  const f = formatter(await getLocale());
  const packages = await verificationPackages(me);
  const { package: preselected } = await searchParams;
  const options = packages
    .filter((p) => p.checks.every((c) => active.includes(String(c.type))))
    .map((p) => ({
      id: p.id,
      name: locale === "en" ? p.name_en : p.name_fa,
      checks: (p.checks as { type: string; count?: number }[]).map((c) => c.type),
      price: f.money(p.price),
      slaDays: p.sla_days,
    }));
  if (preselected && preselected !== "custom" && !options.some((p) => p.id === preselected)) {
    return <VerificationUnavailable locale={locale} />;
  }
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/packages", "/requests"]} />
      </div>
      <NewRequestForm active={active} packages={options} preselected={preselected} />
    </>
  );
}
