import { Card } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Stat } from "@resana/ui/stat";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { api } from "@/lib/api/client";
import { call } from "@/lib/api/raw";
import { verificationChecks } from "@/components/verification-status";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { getMe } from "@/lib/session";
import { verificationPackages } from "@/lib/verification-packages";
import { SettingsForm } from "./settings-form";
import { Webhooks } from "./webhooks";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "settings" });
  return { title: t("title") };
}

async function Body() {
  const t = await getTranslations("settings");
  const k = await getTranslations("kinds");
  const f = formatter(await getLocale());
  const client = await api();
  const settings = unwrap(await client.GET("/v1/org/settings"));
  const [packages, active] = await Promise.all([getMe().then(verificationPackages), verificationChecks()]);
  const usage = unwrap(
    await call<{ month: string; by_type: Record<string, number>; total: number }>("GET", "/v1/org/usage"),
  );
  const hooks = unwrap(
    await call<{ items: { id: string; url: string; events: string[]; status?: string }[] }>("GET", "/v1/org/webhooks"),
  ).items;
  const eventTypes = unwrap(
    await call<{ items: { type: string }[] }>("GET", "/v1/webhook-event-types", { anonymous: true }),
  ).items;
  return (
    <div className="space-y-8">
      <section aria-labelledby="usage" className="space-y-3">
        <SectionTitle id="usage" className="text-lg font-semibold">
          {t("usageTitle", { month: f.digits(usage.month) })}
        </SectionTitle>
        <div className="grid gap-4 sm:grid-cols-3 lg:grid-cols-6">
          <Stat label={t("total")} value={f.digits(usage.total)} />
          {Object.entries(usage.by_type).map(([type, n]) => (
            <Stat key={type} label={k(type as "identity")} value={f.digits(n)} />
          ))}
        </div>
        <p className="text-xs text-muted">{t("billingNote")}</p>
      </section>
      <SettingsForm
        settings={settings}
        packages={packages
          .filter((p) => p.checks.every((check) => active.includes(String(check.type))))
          .map((p) => ({ id: p.id, name: f.locale === "en" ? p.name_en : p.name_fa }))}
      />
      <Card className="p-5">
        <Webhooks hooks={hooks} eventTypes={eventTypes.map((e) => e.type)} />
      </Card>
    </div>
  );
}

export default async function SettingsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("settings");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
        <Body />
      </Suspense>
    </>
  );
}
