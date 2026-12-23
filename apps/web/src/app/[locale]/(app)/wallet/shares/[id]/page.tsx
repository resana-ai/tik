import { Alert } from "@resana/ui/alert";
import { Card } from "@resana/ui/card";
import { CopyButton } from "@resana/ui/copy-button";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-form";
import { Status } from "@/components/status";
import { call, callText } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { revokeShare } from "../../actions";
import { ConfirmShare } from "./confirm-share";

type Props = { params: Promise<{ locale: string; id: string }> };

interface Share {
  id: string;
  url: string;
  status: string;
  expires_at: string;
  view_count: number;
  disclosed_field_count: number;
  audience: { type?: string };
  disclosed_fields: Record<string, string[]>;
}

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "shares" });
  return { title: t("detailTitle") };
}

async function Body({ id }: { id: string }) {
  const t = await getTranslations("shares");
  const f = formatter(await getLocale());
  const share = unwrap(await call<Share>("GET", `/v1/shares/${id}`, { personal: true }));
  const views = unwrap(
    await call<{ view_count: number; items: { viewed_at: string; viewer_kind: string }[] }>(
      "GET",
      `/v1/shares/${id}/views`,
      { personal: true },
    ),
  );
  const qr = share.status === "active" ? await callText(`/v1/shares/${id}/qr`) : null;
  return (
    <>
      <PageHeader
        title={t("detailTitle")}
        description={t("detailBody")}
        meta={<Status value={share.status} />}
        actions={
          share.status === "active" || share.status === "pending_confirmation" ? (
            <ActionButton
              variant="outline"
              action={revokeShare}
              fields={{ id }}
              confirm={{ title: t("revokeTitle"), description: t("revokeBody"), label: t("revoke"), tone: "danger" }}
            >
              {t("revoke")}
            </ActionButton>
          ) : null
        }
      />
      {share.status === "pending_confirmation" ? (
        <Alert tone="warning" title={t("pendingTitle")} className="mb-4">
          <p className="mb-3">{t("pendingBody")}</p>
          <ConfirmShare id={id} />
        </Alert>
      ) : null}
      <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
        <Card className="space-y-4 p-5">
          {share.status === "active" ? (
            <div className="space-y-2">
              <p className="text-sm font-medium">{t("link")}</p>
              <div className="flex items-center gap-2">
                <code
                  className="num-latin min-w-0 flex-1 truncate rounded-control bg-surface-2 px-3 py-2 text-sm"
                  dir="ltr"
                >
                  {share.url}
                </code>
                <CopyButton text={share.url} />
              </div>
            </div>
          ) : null}
          <p className="text-sm text-muted">
            {t("expiresOn", { date: f.date(share.expires_at) })} ·{" "}
            {t("fieldCount", { count: f.digits(share.disclosed_field_count) })}
          </p>
          <div>
            <h2 className="mb-2 font-semibold">
              {t("views")}: {f.digits(views.view_count)}
            </h2>
            <p className="mb-2 text-xs text-muted">{t("viewsNote")}</p>
            <ul className="space-y-1 text-sm">
              {views.items.slice(0, 20).map((v, i) => (
                <li key={i}>
                  {f.dateTime(v.viewed_at)} · {v.viewer_kind === "org" ? t("viewerOrg") : t("viewerLink")}
                </li>
              ))}
            </ul>
          </div>
        </Card>
        {qr ? (
          <Card className="grid place-items-center p-5">
            <div
              role="img"
              aria-label={t("qr")}
              className="w-48 rounded-card bg-white p-2 [&_svg]:h-auto [&_svg]:w-full"
              dangerouslySetInnerHTML={{ __html: qr }}
            />
            <p className="mt-2 text-xs text-muted">{t("qrHint")}</p>
          </Card>
        ) : null}
      </div>
    </>
  );
}

export default async function ShareDetailPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("shares");
  return (
    <Suspense fallback={<SkeletonCards count={2} label={t("loading")} />}>
      <Body id={id} />
    </Suspense>
  );
}
