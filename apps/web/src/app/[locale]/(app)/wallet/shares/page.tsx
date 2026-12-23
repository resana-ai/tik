import { ProductFigure } from "@/components/product-figure";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { Plus } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { Status } from "@/components/status";
import { call } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { formatter } from "@/lib/format";
import { revokeShare } from "../actions";

type Props = { params: Promise<{ locale: string }> };

interface ShareRow {
  id: string;
  url: string;
  status: string;
  expires_at: string;
  disclosed_field_count: number;
  view_count: number;
  audience: { type?: string };
  created_at?: string | null;
}

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "shares" });
  return { title: t("title") };
}

async function Shares() {
  const t = await getTranslations("shares");
  const f = formatter(await getLocale());
  const items = unwrap(await call<{ items: ShareRow[] }>("GET", "/v1/shares", { personal: true })).items;
  if (items.length === 0) {
    return (
      <Card>
        <EmptyState
          art="inbox"
          product={BRAND_ID}
          locale={f.locale}
          title={t("empty")}
          description={t("emptyBody")}
          actions={
            <Button asChild>
              <AppLink href="/wallet/shares/new">{t("new")}</AppLink>
            </Button>
          }
        />
      </Card>
    );
  }
  return (
    <Card className="overflow-x-auto">
      <Table>
        <THead>
          <TR>
            <TH>{t("audience")}</TH>
            <TH>{t("status")}</TH>
            <TH>{t("fields")}</TH>
            <TH>{t("views")}</TH>
            <TH>{t("expires")}</TH>
            <TH>
              <span className="sr-only">{t("actions")}</span>
            </TH>
          </TR>
        </THead>
        <TBody>
          {items.map((s) => (
            <TR key={s.id}>
              <TD mobileLabel={t("audience")}>
                <AppLink href={`/wallet/shares/${s.id}`} className="font-medium text-product-fg hover:underline">
                  {s.audience?.type === "org" ? t("audienceOrg") : t("audienceLink")}
                </AppLink>
              </TD>
              <TD mobileLabel={t("status")}>
                <Status value={s.status} />
              </TD>
              <TD mobileLabel={t("fields")}>{f.digits(s.disclosed_field_count)}</TD>
              <TD mobileLabel={t("views")}>{f.digits(s.view_count)}</TD>
              <TD mobileLabel={t("expires")}>{f.date(s.expires_at)}</TD>
              <TD mobileLabel={t("actions")}>
                {s.status === "active" || s.status === "pending_confirmation" ? (
                  <ActionButton
                    size="sm"
                    variant="ghost"
                    action={revokeShare}
                    fields={{ id: s.id }}
                    confirm={{
                      title: t("revokeTitle"),
                      description: t("revokeBody"),
                      label: t("revoke"),
                      tone: "danger",
                    }}
                  >
                    {t("revoke")}
                  </ActionButton>
                ) : null}
              </TD>
            </TR>
          ))}
        </TBody>
      </Table>
    </Card>
  );
}

export default async function SharesPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("shares");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader
          title={t("title")}
          description={t("description")}
          actions={
            <Button asChild>
              <AppLink href="/wallet/shares/new">
                <Plus aria-hidden /> {t("new")}
              </AppLink>
            </Button>
          }
        />
        <ProductFigure panel links={["/wallet", "/me/requests"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={2} label={t("loading")} />}>
        <Shares />
      </Suspense>
    </>
  );
}
