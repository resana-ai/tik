import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card } from "@resana/ui/card";
import { CheckCircle2, ShieldAlert, XCircle } from "lucide-react";
import type { Metadata } from "next";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ShareExpiry } from "@/components/share-expiry";
import { Assurance, SandboxBadge } from "@/components/status";
import { call } from "@/lib/api/raw";
import { formatter } from "@/lib/format";
import { pick, type Presentation } from "@/lib/types";

type Props = { params: Promise<{ locale: string; shareId: string }> };

export const metadata: Metadata = { robots: { index: false, follow: false }, title: "تیک" };

/**
 * What a verifier sees for a shared link: the claims the owner chose, with the signature, expiry and
 * status of each shown apart. Server-rendered, readable without script; a revoked link says so.
 */
export default async function SharePage({ params }: Props) {
  const { locale, shareId } = await params;
  setRequestLocale(locale);
  const t = await getTranslations({ locale, namespace: "common" });
  return (
    <Suspense
      fallback={
        <p role="status" className="text-muted">
          {t("loading")}
        </p>
      }
    >
      <Share shareId={shareId} />
    </Suspense>
  );
}

async function Share({ shareId }: { shareId: string }) {
  const t = await getTranslations("publicShare");
  const k = await getTranslations("kinds");
  const lang = await getLocale();
  const f = formatter(lang);
  if (!/^[A-Za-z0-9_-]{1,80}$/.test(shareId)) return <Gone />;
  const result = await call<Presentation>("GET", `/v1/shares/${shareId}/presentation`);
  if (result.response.status === 403)
    return (
      <Alert tone="warning" title={t("orgOnlyTitle")}>
        <p className="mb-3">{t("orgOnlyBody")}</p>
        <a
          className="underline"
          href={`/api/auth/login?returnTo=${encodeURIComponent(`${lang === "en" ? "/en" : ""}/v/${shareId}`)}`}
        >
          {t("signIn")}
        </a>
      </Alert>
    );
  if (!result.data) return <Gone />;
  const p = result.data;
  const deadline = Date.parse(p.share.expires_at);
  const servedAt = Date.parse(result.response.headers.get("Date") ?? "");
  if (!Number.isFinite(deadline) || deadline <= servedAt) return <Gone />;
  return (
    <ShareExpiry key={p.share.id} expiresAt={p.share.expires_at} unavailable={<Gone />}>
      <div className="space-y-5">
        <h1 className="text-2xl font-bold">{t("title")}</h1>
        <p className="text-sm text-muted">{t("intro", { issuer: p.issuer.name })}</p>
        {p.sandbox ? (
          <Alert tone="warning" title={t("sandboxTitle")}>
            {t("sandboxBody")}
          </Alert>
        ) : null}
        {p.credentials.map((c) => {
          const ok = c.checks.signature && !c.checks.revoked && !c.checks.expired && !c.checks.suspended;
          return (
            <Card key={c.id} className="space-y-3 p-5" data-testid="shared-credential">
              <div className="flex flex-wrap items-center gap-2">
                <h2 className="text-lg font-semibold">{pick(c.title, lang) || k(c.type as "identity")}</h2>
                <Assurance value={c.assurance_level} />
                <SandboxBadge environment={c.environment} />
                {ok ? (
                  <Badge tone="success">
                    <CheckCircle2 aria-hidden /> {t("valid")}
                  </Badge>
                ) : (
                  <Badge tone="warning">
                    <ShieldAlert aria-hidden /> {t("notValid")}
                  </Badge>
                )}
              </div>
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
              <ul className="space-y-1 text-sm">
                <Check ok={c.checks.signature} label={t("signature")} />
                <Check ok={!c.checks.revoked} label={t("notRevoked")} />
                <Check ok={!c.checks.suspended} label={t("notSuspended")} />
                <Check ok={!c.checks.expired} label={t("notExpired")} />
              </ul>
              <p className="text-xs text-muted">
                {t("issued", { date: f.date(c.issued_at) })}
                {c.expires_at ? ` · ${t("expires", { date: f.date(c.expires_at) })}` : ""}
              </p>
              <details className="text-xs">
                <summary className="cursor-pointer text-muted">{t("technical")}</summary>
                <p className="mt-2 text-muted">{t("technicalBody", { did: p.issuer.did })}</p>
                <code
                  className="num-latin mt-2 block max-h-32 overflow-auto break-all rounded-control bg-surface-2 p-2"
                  dir="ltr"
                >
                  {c.sd_jwt}
                </code>
              </details>
            </Card>
          );
        })}
        <p className="text-xs text-muted">{t("footer", { date: f.dateTime(p.share.expires_at) })}</p>
      </div>
    </ShareExpiry>
  );
}

function Check({ ok, label }: { ok: boolean; label: string }) {
  return (
    <li className="flex items-center gap-2">
      {ok ? (
        <CheckCircle2 aria-hidden className="size-4 text-success-fg" />
      ) : (
        <XCircle aria-hidden className="size-4 text-danger-fg" />
      )}
      <span>{label}</span>
    </li>
  );
}

async function Gone() {
  const t = await getTranslations("publicShare");
  return (
    <Alert tone="danger" title={t("goneTitle")}>
      {t("goneBody")}
    </Alert>
  );
}
