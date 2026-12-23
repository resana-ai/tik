import { verificationChecks, VerificationUnavailable } from "@/components/verification-status";
import { ProductFigure } from "@/components/product-figure";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SectionTitle } from "@resana/ui/section-title";
import { SkeletonCards } from "@resana/ui/skeleton";
import { BadgeCheck, GraduationCap, Briefcase, Award, Users, Share2 } from "lucide-react";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { AppLink } from "@/components/app-link";
import { Assurance, SandboxBadge, Status } from "@/components/status";
import { call } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { formatter } from "@/lib/format";
import { pick, type CredentialView } from "@/lib/types";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "wallet" });
  return { title: t("title") };
}

const ICON: Record<string, React.ReactNode> = {
  identity: <BadgeCheck aria-hidden />,
  degree: <GraduationCap aria-hidden />,
  employment: <Briefcase aria-hidden />,
  certificate: <Award aria-hidden />,
  reference_summary: <Users aria-hidden />,
};

async function Wallet() {
  const t = await getTranslations("wallet");
  const k = await getTranslations("kinds");
  const locale = await getLocale();
  const f = formatter(locale);
  const [creds, profile] = await Promise.all([
    call<{ items: CredentialView[] }>("GET", "/v1/me/credentials", {
      personal: true,
      query: { include_expired: true },
    }),
    call<{ identity_level: string; display_name_fa: string | null }>("GET", "/v1/me/profile-state", { personal: true }),
  ]);
  const active = await verificationChecks();
  const items = unwrap(creds).items;
  const identity = unwrap(profile);
  return (
    <>
      {!active.length && <VerificationUnavailable locale={locale} />}
      {items.length === 0 ? (
        <Card>
          <EmptyState
            art="inbox"
            product={BRAND_ID}
            locale={f.locale}
            title={t("empty")}
            description={t("emptyBody")}
            actions={
              active.includes("identity") && (
                <Button asChild>
                  <AppLink href="/wallet/verify/identity">{t("verifyIdentity")}</AppLink>
                </Button>
              )
            }
          />
        </Card>
      ) : (
        <ul className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
          {items.map((c) => (
            <li key={c.id}>
              <Card className="flex h-full flex-col gap-3 p-5" data-testid="credential-card">
                <div className="flex items-start gap-3">
                  <span className="mt-0.5 text-product-fg">{ICON[c.type]}</span>
                  <div className="min-w-0 flex-1">
                    <h2 className="truncate font-semibold">{pick(c.title, locale) || k(c.type as "identity")}</h2>
                    <p className="text-xs text-muted">{t("issued", { date: f.date(c.issued_at) })}</p>
                  </div>
                  <Status value={c.status} />
                </div>
                <div className="flex flex-wrap gap-1">
                  <Assurance value={c.assurance_level} />
                  <SandboxBadge environment={c.environment} />
                  {c.visibility ? <Badge tone="info">{t("onProfile")}</Badge> : null}
                </div>
                {c.expires_at ? (
                  <p className="text-sm text-muted">{t("expires", { date: f.date(c.expires_at) })}</p>
                ) : null}
                <div className="mt-auto flex gap-2">
                  <Button asChild size="sm" variant="outline">
                    <AppLink href={`/wallet/credentials/${c.id}`}>{t("details")}</AppLink>
                  </Button>
                  {c.status === "active" ? (
                    <Button asChild size="sm">
                      <AppLink href={`/wallet/shares/new?credential=${c.id}`}>
                        <Share2 aria-hidden /> {t("share")}
                      </AppLink>
                    </Button>
                  ) : null}
                </div>
              </Card>
            </li>
          ))}
        </ul>
      )}
      {active.length > 0 && (
        <section aria-labelledby="add" className="mt-8">
          <SectionTitle id="add" className="mb-3 text-lg font-semibold">
            {t("addTitle")}
          </SectionTitle>
          <p className="mb-3 text-sm text-muted">
            {identity.identity_level === "none"
              ? t("identityFirst")
              : t("identityLevel", { level: identity.identity_level })}
          </p>
          <div className="flex flex-wrap gap-2">
            {active.includes("identity") && identity.identity_level === "none" ? (
              <Button asChild>
                <AppLink href="/wallet/verify/identity">{k("identity")}</AppLink>
              </Button>
            ) : null}
            {(["degree", "employment", "certificate", "reference"] as const)
              .filter((type) => active.includes(type))
              .map((type) => (
                <Button asChild key={type} variant="outline">
                  <AppLink href={`/wallet/verify/${type}`}>{k(type)}</AppLink>
                </Button>
              ))}
          </div>
        </section>
      )}
    </>
  );
}

export default async function WalletPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("wallet");
  return (
    <>
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("description")} />
        <ProductFigure panel links={["/me/requests", "/wallet/shares"]} />
      </div>
      <Suspense fallback={<SkeletonCards count={3} label={t("loading")} />}>
        <Wallet />
      </Suspense>
    </>
  );
}
