import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { Assurance, SandboxBadge, Status } from "@/components/status";
import { call } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { formatter } from "@/lib/format";
import { RevokeConsent } from "./revoke-consent";

type Props = { params: Promise<{ locale: string }> };

interface MyRequest {
  id: string;
  organization: string | null;
  self_initiated: boolean;
  status: string;
  role_title: string | null;
  created_at: string;
  has_report: boolean;
  checks: {
    id: string;
    type: string;
    status: string;
    result: string | null;
    assurance_level: string | null;
    environment: string;
    consent_id: string | null;
  }[];
  notices: { id: string; status: string; response_due_at: string; check_ids: string[] }[];
}

interface Consent {
  id: string;
  request_id: string;
  organization: string | null;
  granted_at: string;
  revoked_at: string | null;
  self_initiated: boolean;
}

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "me" });
  return { title: t("title") };
}

async function Body() {
  const t = await getTranslations("me");
  const k = await getTranslations("kinds");
  const f = formatter(await getLocale());
  const requests = unwrap(
    await call<{ items: MyRequest[] }>("GET", "/v1/me/requests", { personal: true }),
  ).items.filter((r) => !r.self_initiated);
  const consents = unwrap(await call<{ items: Consent[] }>("GET", "/v1/consents", { personal: true })).items.filter(
    (c) => !c.self_initiated,
  );
  return (
    <div className="space-y-8">
      {requests.length === 0 ? (
        <Card>
          <EmptyState
            art="inbox"
            product={BRAND_ID}
            locale={f.locale}
            title={t("empty")}
            description={t("emptyBody")}
          />
        </Card>
      ) : (
        <ul className="space-y-4">
          {requests.map((r) => (
            <li key={r.id}>
              <Card className="space-y-3 p-5" data-testid="my-request">
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-lg font-semibold">{r.organization ?? "—"}</h2>
                  <Status value={r.status} />
                  {r.role_title ? <span className="text-sm text-muted">{r.role_title}</span> : null}
                  <span className="ms-auto text-xs text-muted">{f.date(r.created_at)}</span>
                </div>
                <ul className="space-y-1 text-sm">
                  {r.checks.map((c) => (
                    <li key={c.id} className="flex flex-wrap items-center gap-2">
                      <span className="min-w-24 font-medium">{k(c.type as "identity")}</span>
                      <Status value={c.result ?? c.status} />
                      <Assurance value={c.assurance_level} />
                      <SandboxBadge environment={c.environment} />
                    </li>
                  ))}
                </ul>
                {r.notices.map((n) => (
                  <p key={n.id} className="flex flex-wrap items-center gap-2 text-sm">
                    <Badge tone="warning">{t("notice")}</Badge>
                    <AppLink href={`/me/requests/${r.id}#notice-${n.id}`} className="text-product-fg hover:underline">
                      {t("noticeDue", { date: f.date(n.response_due_at) })}
                    </AppLink>
                  </p>
                ))}
                {r.has_report ? (
                  <Button asChild size="sm" variant="outline">
                    <AppLink href={`/me/requests/${r.id}`}>{t("openCopy")}</AppLink>
                  </Button>
                ) : null}
              </Card>
            </li>
          ))}
        </ul>
      )}
      <section aria-labelledby="consents" className="space-y-3">
        <SectionTitle id="consents" className="text-lg font-semibold">
          {t("consents")}
        </SectionTitle>
        <p className="text-sm text-muted">{t("consentsBody")}</p>
        <ul className="divide-y divide-line rounded-card border border-line">
          {consents.length === 0 ? <li className="p-4 text-sm text-muted">{t("noConsents")}</li> : null}
          {consents.map((c) => (
            <li key={c.id} className="flex flex-wrap items-center gap-3 p-4">
              <span className="font-medium">{c.organization ?? "—"}</span>
              <span className="text-sm text-muted">{f.date(c.granted_at)}</span>
              {c.revoked_at ? (
                <Badge>{t("revokedOn", { date: f.date(c.revoked_at) })}</Badge>
              ) : (
                <RevokeConsent id={c.id} />
              )}
            </li>
          ))}
        </ul>
      </section>
    </div>
  );
}

export default async function MyRequestsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("me");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/wallet", "/wallet/shares"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={2} label={t("loading")} />}>
        <Body />
      </Suspense>
    </>
  );
}
