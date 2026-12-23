import { verificationChecks, VerificationUnavailable } from "@/components/verification-status";
import { CopilotReview } from "@/components/copilot-review";
import { copilotContext } from "@/lib/copilot";
import { getMe } from "@/lib/session";
import { BookOpenText, ClipboardList, Plus, Share2, Wallet } from "lucide-react";
import { Link as BoardLink } from "@/i18n/navigation";
import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { filtered, listQuery, ListFilters } from "@/components/list-filters-server";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { Pager } from "@/components/pager";
import { Status } from "@/components/status";
import { api } from "@/lib/api/client";
import { unwrap } from "@/lib/api/server";
import { accessStamp } from "@/lib/request-access";
import { BRAND_ID } from "@/lib/constants";
import { formatter } from "@/lib/format";
import { requestStatuses as STATUSES } from "@/lib/request-views";
import { RequestViews } from "./request-views";

type Props = {
  params: Promise<{ locale: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
};

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "requests" });
  return { title: t("title") };
}

async function Requests({ searchParams }: { searchParams: Props["searchParams"] }) {
  const sp = await searchParams;
  const [active, me] = await Promise.all([verificationChecks(), getMe()]);
  if (!accessStamp(me, "requests")) return null;
  const viewer = !me?.can_request && me?.relations?.includes("viewer") && !me.relations.includes("hiring_manager");
  const t = await getTranslations("requests");
  const f = formatter(await getLocale());
  const fa = f.locale === "fa";
  const page = unwrap(
    await (await api()).GET("/v1/verification-requests", { params: { query: { ...listQuery(sp), limit: 20 } } }),
  );
  const items = page.items;
  return (
    <>
      {me?.can_request && !active.length && <VerificationUnavailable locale={f.locale} />}
      <CopilotReview locale={f.locale} context={me?.can_request ? copilotContext(me.org_id, me.orgs) : null} />
      <div className="overview-strip" aria-label={f.locale === "fa" ? "تعداد در هر وضعیت" : "How many in each state"}>
        {(["awaiting_consent", "in_progress", "report_ready"] as const).map((state) => (
          <AppLink
            key={state}
            href={"/requests?status=" + state}
            data-slot="stat"
            className="flex items-center justify-between gap-3 text-sm hover:text-product-fg"
          >
            <span>{t(`statuses.${state}`)}</span>
            <b className="text-xl">{f.digits(page.by_status[state] ?? 0)}</b>
          </AppLink>
        ))}
      </div>
      <Suspense fallback={null}>
        <RequestViews locale={f.locale} filters={listQuery(sp)} />
      </Suspense>
      {items.length === 0 && !filtered(sp) ? (
        <Card>
          <EmptyState
            art="inbox"
            product={BRAND_ID}
            locale={f.locale}
            title={t("empty")}
            description={
              !me?.can_request
                ? fa
                  ? "فقط درخواست‌هایی که تیم استخدام با شما به اشتراک گذاشته است اینجا نمایش داده می‌شوند."
                  : "Requests appear here when your recruiting team shares them with you."
                : active.length
                  ? t("emptyBody")
                  : fa
                    ? "پس از فعال شدن خدمات بررسی، می‌توانید درخواست جدید بسازید."
                    : "You can start a new request when verification services are available."
            }
          />
        </Card>
      ) : (
        <Card className="p-3">
          <ListFilters
            fa={fa}
            title={fa ? "پیگیری درخواست‌ها" : "Request follow-up"}
            search={viewer ? (fa ? "شناسهٔ درخواست" : "Request ID") : t("search")}
            selects={[
              {
                name: "status",
                label: t("filterStatus"),
                options: STATUSES.map((s) => ({ value: s, label: t(`statuses.${s}`) })),
              },
              {
                name: "check_status",
                label: fa ? "نیاز به پیگیری" : "Follow-up",
                options: [
                  { value: "awaiting_input", label: fa ? "مدارک ناقص" : "Missing evidence" },
                  { value: "awaiting_provider", label: fa ? "در انتظار پاسخ سرویس" : "Waiting for provider" },
                ],
              },
              {
                name: "overdue",
                label: fa ? "زمان‌بندی" : "Deadline status",
                options: [
                  { value: "true", label: t("overdue") },
                  { value: "false", label: fa ? "در مهلت" : "Not overdue" },
                ],
              },
            ]}
            sorts={[
              { value: "-created", label: fa ? "جدیدترین" : "Newest first" },
              { value: "created", label: fa ? "قدیمی‌ترها" : "Oldest first" },
              { value: "due", label: fa ? "نزدیک‌ترین مهلت" : "Closest deadline" },
              { value: "left", label: fa ? "کمترین بررسی باقی‌مانده" : "Fewest checks left" },
              { value: "-left", label: fa ? "بیشترین بررسی باقی‌مانده" : "Most checks left" },
            ]}
            total={page.total}
          >
            <div className="overflow-x-auto">
              <Table aria-label={t("title")}>
                <THead>
                  <TR>
                    <TH>{t("candidate")}</TH>
                    <TH>{t("role")}</TH>
                    <TH>{t("status")}</TH>
                    <TH>{t("progress")}</TH>
                    <TH>{t("due")}</TH>
                    <TH>{t("created")}</TH>
                  </TR>
                </THead>
                <TBody>
                  {items.map((r) => (
                    <TR key={r.id}>
                      <TD mobileLabel={t("candidate")}>
                        <AppLink
                          href={`/requests/${r.id}`}
                          className="font-medium text-product-fg hover:underline max-sm:inline-flex max-sm:min-h-11 max-sm:min-w-11 max-sm:items-center"
                        >
                          {r.candidate_name ?? <bdi className="break-all">{r.id}</bdi>}
                        </AppLink>
                        {r.external_ref ? (
                          <span className="num-latin block text-xs text-muted">
                            <bdi dir="ltr">{r.external_ref}</bdi>
                          </span>
                        ) : null}
                      </TD>
                      <TD mobileLabel={t("role")}>{r.role_title ?? "—"}</TD>
                      <TD mobileLabel={t("status")}>
                        <Status value={r.status} />
                        {r.awaiting_input ? (
                          <div className="mt-1 text-xs">
                            {fa ? "مدارک ناقص" : "Missing evidence"} · {f.digits(r.awaiting_input)}
                          </div>
                        ) : null}
                        {r.awaiting_provider ? (
                          <div className="mt-1 text-xs">
                            {fa ? "در انتظار پاسخ سرویس" : "Waiting for provider"} · {f.digits(r.awaiting_provider)}
                          </div>
                        ) : null}
                        {r.overdue ? <Badge tone="warning">{t("overdue")}</Badge> : null}
                      </TD>
                      <TD mobileLabel={t("progress")}>
                        {t("progressOf", { done: f.digits(r.completed_checks), total: f.digits(r.total_checks) })}
                      </TD>
                      <TD mobileLabel={t("due")}>{f.date(r.due_at)}</TD>
                      <TD mobileLabel={t("created")}>{f.date(r.created_at)}</TD>
                    </TR>
                  ))}
                </TBody>
              </Table>
            </div>
          </ListFilters>
        </Card>
      )}
      <Pager path="/requests" params={sp} next={page.next_cursor} />
    </>
  );
}

async function NewRequestButton() {
  const t = await getTranslations("requests");
  if (!(await verificationChecks()).length || !(await getMe())?.can_request) return null;
  return (
    <Button asChild>
      <AppLink href="/requests/new">
        <Plus aria-hidden /> {t("new")}
      </AppLink>
    </Button>
  );
}

export default async function RequestsPage(props: Props) {
  const { locale } = await props.params;
  setRequestLocale(locale);
  const t = await getTranslations("requests");
  return (
    <>
      <div className="workspace-intro">
        <PageHeader
          title={t("title")}
          description={t("description")}
          actions={
            <Suspense fallback={null}>
              <NewRequestButton />
            </Suspense>
          }
        />
        <ProductFigure panel links={["/packages", "/verify"]} />
      </div>
      <nav className="board-actions" aria-label={locale === "fa" ? "دسترسی سریع" : "Quick actions"}>
        <BoardLink href="/me/requests">
          <ClipboardList aria-hidden />
          {locale === "fa" ? "درخواست‌های مربوط به من" : "Requests about me"}
        </BoardLink>
        <BoardLink href="/wallet">
          <Wallet aria-hidden />
          {locale === "fa" ? "کیف مدارک" : "Wallet"}
        </BoardLink>
        <BoardLink href="/wallet/shares">
          <Share2 aria-hidden />
          {locale === "fa" ? "مدارک اشتراکی" : "Shared credentials"}
        </BoardLink>
        <BoardLink href="/docs">
          <BookOpenText aria-hidden />
          {locale === "fa" ? "راهنما" : "Guide"}
        </BoardLink>
      </nav>
      <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
        <Requests searchParams={props.searchParams} />
      </Suspense>
    </>
  );
}
