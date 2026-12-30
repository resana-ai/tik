import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Timeline } from "@resana/ui/timeline";
import { FileText } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { Assurance, SandboxBadge, Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { call } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { accessStamp } from "@/lib/request-access";
import { formatter } from "@/lib/format";
import { getMe } from "@/lib/session";
import type { TimelineEntry } from "@/lib/types";
import { cancelRequest, remindCandidate } from "../actions";
import { invitationContact } from "./invitation-contact";
import { NoticeForm } from "./notice-form";

type Props = { params: Promise<{ locale: string; id: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "request" });
  return { title: t("title") };
}

const NEGATIVE = new Set(["not_verified", "discrepancy", "unable_to_verify"]);

async function Detail({ id }: { id: string }) {
  const t = await getTranslations("request");
  const k = await getTranslations("kinds");
  const r = await getTranslations("result");
  const f = formatter(await getLocale());
  const me = await getMe();
  if (!accessStamp(me, "requests")) return null;
  const detail = await (
    await api()
  ).GET("/v1/verification-requests/{request_id}", { params: { path: { request_id: id } } });
  const request = unwrap(detail);
  const target = invitationContact(request.invite?.channels, request.candidate_contact);
  const canWrite = Boolean(me?.can_request);
  const canReadReport = canWrite || Boolean(me?.relations?.includes("hiring_manager"));
  const timeline = unwrap(
    await call<{ items: TimelineEntry[] }>("GET", `/v1/verification-requests/${id}/timeline`),
  ).items;
  const fa = f.locale === "fa";
  const canRemind = canWrite && ["awaiting_consent", "in_progress"].includes(request.status);
  const final = ["delivered", "expired", "cancelled"].includes(request.status);
  const hasReport =
    ["report_ready", "delivered"].includes(request.status) || request.checks.some((c) => c.status === "completed");
  const negative = request.checks.filter((c) => c.result && NEGATIVE.has(c.result));
  return (
    <>
      <PageHeader
        title={request.candidate_name ?? t("title")}
        description={[request.role_title, request.external_ref].filter(Boolean).join(" · ")}
        meta={
          <>
            <Status value={request.status} />
            {request.test_mode ? <Badge tone="warning">{t("testMode")}</Badge> : null}
          </>
        }
        actions={
          <>
            {canReadReport && hasReport ? (
              <Button asChild>
                <AppLink href={`/reports/${id}`}>
                  <FileText aria-hidden /> {t("openReport")}
                </AppLink>
              </Button>
            ) : null}
            {canWrite && !final ? (
              <>
                {canRemind &&
                request.checks.some(
                  (c) => c.status === "pending_consent" || (c.type === "reference" && c.status === "awaiting_input"),
                ) ? (
                  <ActionButton variant="outline" action={remindCandidate} fields={{ id }} success={t("reminded")}>
                    {t("remind")}
                  </ActionButton>
                ) : null}
                <ActionButton
                  variant="ghost"
                  action={cancelRequest}
                  fields={{ id }}
                  confirm={{
                    title: t("cancelTitle"),
                    description: t("cancelBody"),
                    label: t("cancelConfirm"),
                    tone: "danger",
                  }}
                >
                  {t("cancel")}
                </ActionButton>
              </>
            ) : null}
          </>
        }
      />
      {(request.fit_warnings ?? []).length > 0 ? (
        <Alert tone="warning" title={t("fitTitle")} className="mb-4">
          {(request.fit_warnings ?? []).map((w) => String((w as { message?: string }).message ?? "")).join(" ")}
        </Alert>
      ) : null}
      {request.status === "awaiting_consent" && request.invite ? (
        <Alert tone="info" title={t("waitingConsentTitle")} className="mb-4">
          {target.kind === "contact"
            ? t("waitingConsentBody", { contact: target.masked, date: f.date(request.invite.expires_at) })
            : t("waitingConsentBy", { channel: target.kind, date: f.date(request.invite.expires_at) })}
        </Alert>
      ) : null}
      <div className="grid grid-cols-[minmax(0,1fr)] gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
        <div className="space-y-6">
          <Card className="overflow-x-auto">
            <Table>
              <THead>
                <TR>
                  <TH>{t("check")}</TH>
                  <TH>{t("state")}</TH>
                  <TH>{t("result")}</TH>
                  <TH>{t("evidence")}</TH>
                </TR>
              </THead>
              <TBody>
                {request.checks.map((c) => (
                  <TR key={c.id}>
                    <TD mobileLabel={t("check")} className="font-medium">
                      {k(c.type)}
                      {c.type === "reference" && c.total_count ? (
                        <span className="block text-xs text-muted">
                          {t("referenceProgress", {
                            done: f.digits(c.completed_count ?? 0),
                            total: f.digits(c.total_count),
                          })}
                        </span>
                      ) : null}
                    </TD>
                    <TD mobileLabel={t("state")}>
                      <Status value={c.status} />
                      {canRemind && c.status === "awaiting_input" && c.type !== "reference" ? (
                        <div className="mt-2">
                          <ActionButton
                            variant="outline"
                            size="sm"
                            action={remindCandidate}
                            fields={{ id, check_id: c.id }}
                            confirm={{
                              title: fa ? `درخواست تکمیل «${k(c.type)}»` : `Request a correction for ${k(c.type)}?`,
                              description: fa
                                ? "پیوند امن همین مورد برای متقاضی فرستاده می‌شود. برای هر درخواست فقط یک یادآوری در ۲۴ ساعت مجاز است."
                                : "The applicant will receive a secure link to this check. Only one reminder per request is allowed in 24 hours.",
                              label: fa ? "ارسال پیوند" : "Send link",
                            }}
                            success={t("reminded")}
                          >
                            {fa ? "درخواست تکمیل مدرک" : "Request correction"}
                          </ActionButton>
                        </div>
                      ) : null}
                      {c.status === "awaiting_provider" ? (
                        <div className="mt-1 max-w-60 whitespace-normal text-xs text-muted">
                          {fa
                            ? "سرویس هنوز پاسخ نداده است. متقاضی نیازی به اقدام ندارد."
                            : "Provider response pending. No applicant action is needed."}
                        </div>
                      ) : null}
                    </TD>
                    <TD mobileLabel={t("result")}>
                      {c.result ? (
                        <span className="inline-flex flex-wrap items-center gap-1">
                          <Status value={c.result} />
                          <span className="sr-only">{r(c.result)}</span>
                        </span>
                      ) : (
                        "—"
                      )}
                    </TD>
                    <TD mobileLabel={t("evidence")}>
                      {c.assurance_level || c.environment === "sandbox" ? (
                        <span className="inline-flex flex-wrap gap-1">
                          <Assurance value={c.assurance_level} />
                          <SandboxBadge environment={c.environment} />
                        </span>
                      ) : (
                        "—"
                      )}
                    </TD>
                  </TR>
                ))}
              </TBody>
            </Table>
          </Card>
          {canWrite && negative.length > 0 ? (
            <NoticeForm
              requestId={id}
              checks={negative.map((c) => ({ id: c.id, label: `${k(c.type)} — ${c.result ? r(c.result) : ""}` }))}
            />
          ) : null}
        </div>
        <Card className="p-5">
          <SectionTitle className="mb-4 text-lg font-semibold">{t("timeline")}</SectionTitle>
          <Timeline
            items={timeline.map((e, i) => ({
              id: String(i),
              title: t.has(`events.${e.event.replaceAll(".", "_")}`)
                ? t(`events.${e.event.replaceAll(".", "_")}`)
                : e.event,
              description: e.type ? k(e.type as "identity") : undefined,
              time: f.dateTime(e.at),
              datetime: e.at,
            }))}
          />
        </Card>
      </div>
    </>
  );
}

export default async function RequestPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("request");
  return (
    <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
      <Detail id={id} />
    </Suspense>
  );
}
