import { Badge } from "@resana/ui/badge";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { Field } from "@resana/ui/field";
import { Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { notFound } from "next/navigation";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { Status } from "@/components/status";
import { call } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { formatter } from "@/lib/format";
import { getMe } from "@/lib/session";
import { decideDispute } from "../actions";

type Props = { params: Promise<{ locale: string }> };

interface Dispute {
  id: string;
  check_type: string | null;
  status: string;
  sla_due_at: string;
  overdue: boolean;
  reason: string;
  evidence: number;
  proposal: Record<string, string> | null;
}

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "console" });
  return { title: t("disputesTitle") };
}

async function Disputes() {
  const t = await getTranslations("console");
  const k = await getTranslations("kinds");
  const f = formatter(await getLocale());
  if (!(await getMe())?.is_staff) notFound();
  const items = unwrap(await call<{ items: Dispute[] }>("GET", "/v1/ops/disputes", { personal: true })).items;
  if (items.length === 0)
    return (
      <Card>
        <EmptyState
          art="inbox"
          product={BRAND_ID}
          locale={f.locale}
          title={t("noDisputes")}
          description={t("noDisputesBody")}
        />
      </Card>
    );
  return (
    <ul className="space-y-4">
      {items.map((d) => (
        <li key={d.id}>
          <Card className="space-y-3 p-5" data-testid="dispute">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-semibold">{d.check_type ? k(d.check_type as "identity") : "—"}</h2>
              <Status value={d.status} />
              {d.overdue ? <Badge tone="warning">{t("overdue")}</Badge> : null}
              <span className="ms-auto text-xs text-muted">
                {t("sla")}: {f.dateTime(d.sla_due_at)} · {t("evidence", { count: f.digits(d.evidence) })}
              </span>
            </div>
            <blockquote className="border-s-2 border-line ps-3 text-sm">{d.reason}</blockquote>
            {d.proposal ? <p className="text-sm">{t("proposal", { outcome: d.proposal.outcome ?? "" })}</p> : null}
            <ActionForm
              action={decideDispute}
              success={t("decided")}
              className="grid gap-3 sm:grid-cols-[10rem_1fr_auto] sm:items-end"
            >
              <input type="hidden" name="id" value={d.id} />
              <Field label={t("outcome")}>
                <NativeSelect name="outcome" defaultValue={d.proposal?.outcome ?? "rejected"}>
                  <option value="upheld">{t("outcomes.upheld")}</option>
                  <option value="rejected">{t("outcomes.rejected")}</option>
                </NativeSelect>
              </Field>
              <Field label={t("reason")}>
                <Textarea name="reason" rows={1} required />
              </Field>
              <SubmitButton size="sm">{d.proposal ? t("approveSecond") : t("decide")}</SubmitButton>
            </ActionForm>
          </Card>
        </li>
      ))}
    </ul>
  );
}

export default async function DisputesPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("console");
  return (
    <>
      <PageHeader title={t("disputesTitle")} description={t("disputesBody")} />
      <Suspense fallback={<SkeletonCards count={2} label={t("loading")} />}>
        <Disputes />
      </Suspense>
    </>
  );
}
