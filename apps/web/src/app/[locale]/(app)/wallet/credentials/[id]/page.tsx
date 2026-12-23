import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Share2 } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-form";
import { AppLink } from "@/components/app-link";
import { Assurance, SandboxBadge, Status } from "@/components/status";
import { call } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { pick, type CredentialView } from "@/lib/types";
import { deleteCredential } from "../../actions";
import { ExportButton } from "./export-button";
import { VisibilitySwitch } from "./visibility-switch";

type Props = { params: Promise<{ locale: string; id: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "credential" });
  return { title: t("title") };
}

async function Body({ id }: { id: string }) {
  const t = await getTranslations("credential");
  const k = await getTranslations("kinds");
  const locale = await getLocale();
  const f = formatter(locale);
  const c = unwrap(await call<CredentialView>("GET", `/v1/me/credentials/${id}`, { personal: true }));
  const title = pick(c.title, locale) || k(c.type as "identity");
  return (
    <>
      <PageHeader
        title={title}
        description={t("description")}
        meta={
          <>
            <Status value={c.status} />
            <Assurance value={c.assurance_level} />
            <SandboxBadge environment={c.environment} />
          </>
        }
        actions={
          c.status === "active" ? (
            <Button asChild>
              <AppLink href={`/wallet/shares/new?credential=${c.id}`}>
                <Share2 aria-hidden /> {t("share")}
              </AppLink>
            </Button>
          ) : null
        }
      />
      {c.environment === "sandbox" ? (
        <Alert tone="warning" title={t("sandboxTitle")} className="mb-4">
          {t("sandboxBody")}
        </Alert>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <Card className="space-y-4 p-5">
          <SectionTitle className="text-lg font-semibold">{t("claims")}</SectionTitle>
          {c.claims ? (
            <dl className="grid gap-3 sm:grid-cols-2">
              {Object.entries(c.claims).map(([key, value]) => (
                <div key={key}>
                  <dt className="text-xs text-muted">{t.has(`fields.${key}`) ? t(`fields.${key}`) : key}</dt>
                  <dd className="num-latin text-sm" dir="auto">
                    {typeof value === "object" ? JSON.stringify(value) : String(value)}
                  </dd>
                </div>
              ))}
            </dl>
          ) : (
            <p className="text-sm text-muted">{t("noClaims")}</p>
          )}
          <p className="text-xs text-muted">{t("never", { fields: (c.never_disclosable ?? []).join("، ") })}</p>
          <p className="text-xs text-muted">
            {t("issued", { date: f.date(c.issued_at) })}
            {c.expires_at ? ` · ${t("expires", { date: f.date(c.expires_at) })}` : ""}
          </p>
        </Card>
        <div className="space-y-4">
          {c.status === "active" ? (
            <Card className="space-y-4 p-5">
              <VisibilitySwitch id={c.id} initial={c.visibility} sandbox={c.environment === "sandbox"} />
              <ExportButton id={c.id} />
            </Card>
          ) : null}
          <Card className="space-y-2 p-5">
            <SectionTitle className="font-semibold">{t("sharesTitle")}</SectionTitle>
            {c.shares?.length ? (
              <ul className="space-y-1 text-sm">
                {c.shares.map((s) => (
                  <li key={s.id} className="flex items-center justify-between gap-2">
                    <AppLink href={`/wallet/shares/${s.id}`} className="text-product-fg hover:underline">
                      {f.date(s.expires_at)}
                    </AppLink>
                    <Status value={s.status} />
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-sm text-muted">{t("noShares")}</p>
            )}
          </Card>
          <Card className="p-5">
            <ActionButton
              variant="ghost"
              action={deleteCredential}
              fields={{ id: c.id }}
              confirm={{ title: t("deleteTitle"), description: t("deleteBody"), label: t("delete"), tone: "danger" }}
            >
              {t("delete")}
            </ActionButton>
          </Card>
        </div>
      </div>
    </>
  );
}

export default async function CredentialPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("credential");
  return (
    <Suspense fallback={<SkeletonCards count={2} label={t("loading")} />}>
      <Body id={id} />
    </Suspense>
  );
}
