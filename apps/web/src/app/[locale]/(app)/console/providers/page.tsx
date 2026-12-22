import { Badge } from "@resana/ui/badge";
import { Card } from "@resana/ui/card";
import { Input } from "@resana/ui/input";
import { PageHeader } from "@resana/ui/page-header";
import { NativeSelect } from "@resana/ui/select";
import { SkeletonCards } from "@resana/ui/skeleton";
import { Table, TBody, TD, TH, THead, TR } from "@resana/ui/table";
import { notFound } from "next/navigation";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { Status } from "@/components/status";
import { call } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { formatter } from "@/lib/format";
import { getMe } from "@/lib/session";
import type { ProviderView } from "@/lib/types";
import { patchProvider } from "../actions";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "console" });
  return { title: t("providersTitle") };
}

async function Providers() {
  const t = await getTranslations("console");
  const f = formatter(await getLocale());
  if (!(await getMe())?.is_staff) notFound();
  const items = unwrap(await call<{ items: ProviderView[] }>("GET", "/v1/ops/providers", { personal: true })).items;
  return (
    <Card className="overflow-x-auto">
      <Table>
        <THead>
          <TR>
            <TH>{t("provider")}</TH>
            <TH>{t("kind")}</TH>
            <TH>{t("health")}</TH>
            <TH>{t("latency")}</TH>
            <TH>{t("usage")}</TH>
            <TH>{t("priority")}</TH>
          </TR>
        </THead>
        <TBody>
          {items.map((p) => (
            <TR key={p.id}>
              <TD mobileLabel={t("provider")} className="num-latin font-medium" dir="ltr">
                {p.id}
                {p.sandbox ? (
                  <Badge tone="warning" className="ms-2">
                    {t("sandboxProvider")}
                  </Badge>
                ) : null}
              </TD>
              <TD mobileLabel={t("kind")}>{p.kind}</TD>
              <TD mobileLabel={t("health")}>
                <Status value={p.status} />
                {p.circuit_open ? <Badge tone="danger">{t("circuitOpen")}</Badge> : null}
              </TD>
              <TD mobileLabel={t("latency")}>
                {p.last_latency_ms == null ? "—" : `${f.digits(p.last_latency_ms)} ms`}
              </TD>
              <TD mobileLabel={t("usage")}>
                {f.digits(p.used_today)}
                {p.daily_quota ? ` / ${f.digits(p.daily_quota)}` : ""}
              </TD>
              <TD mobileLabel={t("priority")}>
                <ActionForm action={patchProvider} success={t("saved")} className="flex items-center gap-2">
                  <input type="hidden" name="id" value={p.id} />
                  <Input
                    name="priority"
                    type="number"
                    defaultValue={p.priority}
                    className="w-20"
                    ltr
                    aria-label={t("priority")}
                  />
                  <NativeSelect name="status" defaultValue={p.status} aria-label={t("health")}>
                    {["healthy", "degraded", "down", "disabled"].map((s) => (
                      <option key={s} value={s}>
                        {t(`providerStatus.${s}` as "providerStatus.healthy")}
                      </option>
                    ))}
                  </NativeSelect>
                  <SubmitButton size="sm" variant="outline">
                    {t("save")}
                  </SubmitButton>
                </ActionForm>
              </TD>
            </TR>
          ))}
        </TBody>
      </Table>
    </Card>
  );
}

export default async function ProvidersPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("console");
  return (
    <>
      <PageHeader title={t("providersTitle")} description={t("providersBody")} />
      <Suspense fallback={<SkeletonCards count={2} label={t("loading")} />}>
        <Providers />
      </Suspense>
    </>
  );
}
