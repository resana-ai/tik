import { Button } from "@resana/ui/button";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Printer } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { ReportView } from "@/components/report-view";
import { call } from "@/lib/api/raw";
import { getMe } from "@/lib/session";
import { unwrap } from "@/lib/api/server";
import { accessStamp } from "@/lib/request-access";
import { formatter } from "@/lib/format";
import type { Report } from "@/lib/types";

type Props = { params: Promise<{ locale: string; id: string }>; searchParams: Promise<{ version?: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "report" });
  return { title: t("title") };
}

async function Body({ id, version }: { id: string; version?: string }) {
  const t = await getTranslations("report");
  const f = formatter(await getLocale());
  if (!accessStamp(await getMe(), "reports")) return null;
  const report = unwrap(await call<Report>("GET", `/v1/verification-requests/${id}/report`, { query: { version } }));
  const versions = unwrap(
    await call<{ items: { version: number; reason: string; created_at: string }[] }>(
      "GET",
      `/v1/verification-requests/${id}/report/versions`,
    ),
  ).items;
  return (
    <>
      <PageHeader
        title={t("title")}
        description={t("description")}
        actions={
          <Button asChild variant="outline">
            <AppLink href={`/reports/${id}/print`}>
              <Printer aria-hidden /> {t("print")}
            </AppLink>
          </Button>
        }
      />
      {versions.length > 1 ? (
        <nav aria-label={t("versions")} className="mb-4 flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted">{t("versions")}</span>
          {versions.map((v) => (
            <AppLink
              key={v.version}
              href={`/reports/${id}?version=${v.version}`}
              aria-current={v.version === report.version ? "page" : undefined}
              className="rounded-control border border-line px-2.5 py-1 aria-[current=page]:border-product-strong aria-[current=page]:bg-product-soft"
            >
              {f.digits(v.version)} · {t(`reasons.${v.reason}` as "reasons.initial")}
            </AppLink>
          ))}
        </nav>
      ) : null}
      <ReportView report={report} audience="employer" />
    </>
  );
}

export default async function ReportPage({ params, searchParams }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("report");
  const { version } = await searchParams;
  return (
    <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
      <Body id={id} version={version} />
    </Suspense>
  );
}
