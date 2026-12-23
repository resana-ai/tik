import { Alert } from "@resana/ui/alert";
import { Card } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-form";
import { ReportView } from "@/components/report-view";
import { call } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import type { Report } from "@/lib/types";
import { addToWallet } from "../../actions";
import { DisputeForm, NoticeResponse } from "./forms";

type Props = { params: Promise<{ locale: string; id: string }> };

interface MyRequest {
  id: string;
  checks: { id: string; type: string; status: string; result: string | null; environment: string }[];
  notices: { id: string; status: string; response_due_at: string; check_ids: string[] }[];
}

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "me" });
  return { title: t("copyTitle") };
}

async function Body({ id }: { id: string }) {
  const t = await getTranslations("me");
  const k = await getTranslations("kinds");
  const f = formatter(await getLocale());
  const report = unwrap(await call<Report>("GET", `/v1/me/requests/${id}/report`, { personal: true }));
  const mine = unwrap(await call<{ items: MyRequest[] }>("GET", "/v1/me/requests", { personal: true })).items.find(
    (r) => r.id === id,
  );
  const checks = mine?.checks ?? [];
  return (
    <>
      <PageHeader title={t("copyTitle")} description={t("copyBody")} />
      {(mine?.notices ?? []).map((n) => (
        <Alert key={n.id} tone="warning" title={t("noticeTitle")} className="mb-4" id={`notice-${n.id}`}>
          <p className="mb-3">{t("noticeText", { date: f.date(n.response_due_at) })}</p>
          {n.status === "sent" ? <NoticeResponse noticeId={n.id} /> : <p className="text-sm">{t("noticeDone")}</p>}
        </Alert>
      ))}
      <ReportView report={report} audience="candidate" />
      <section className="mt-8 grid gap-4 md:grid-cols-2">
        <Card className="space-y-3 p-5">
          <SectionTitle className="text-lg font-semibold">{t("keepTitle")}</SectionTitle>
          <p className="text-sm text-muted">{t("keepBody")}</p>
          {checks
            .filter((c) => c.result === "verified" && c.type !== "reference")
            .map((c) => (
              <ActionButton
                key={c.id}
                variant="outline"
                action={addToWallet}
                fields={{ check_id: c.id }}
                success={t("kept")}
              >
                {t("keep", { type: k(c.type as "identity") })}
              </ActionButton>
            ))}
        </Card>
        <Card className="space-y-3 p-5">
          <SectionTitle className="text-lg font-semibold">{t("disputeTitle")}</SectionTitle>
          <p className="text-sm text-muted">{t("disputeBody")}</p>
          <DisputeForm
            checks={checks.filter((c) => c.result).map((c) => ({ id: c.id, label: k(c.type as "identity") }))}
          />
        </Card>
      </section>
    </>
  );
}

export default async function MyReportPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("me");
  return (
    <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
      <Body id={id} />
    </Suspense>
  );
}
