import { Badge } from "@resana/ui/badge";
import { Card } from "@resana/ui/card";
import { EmptyState } from "@resana/ui/empty-state";
import { PageHeader } from "@resana/ui/page-header";
import { SkeletonCards } from "@resana/ui/skeleton";
import { notFound } from "next/navigation";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { Suspense } from "react";
import { ActionButton } from "@/components/action-form";
import { SandboxBadge, Status } from "@/components/status";
import { call } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { BRAND_ID } from "@/lib/constants";
import { formatter } from "@/lib/format";
import { getMe } from "@/lib/session";
import type { OpsTask } from "@/lib/types";
import { claimTask } from "../actions";
import { DecisionForm } from "./decision-form";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "console" });
  return { title: t("opsTitle") };
}

async function Tasks() {
  const t = await getTranslations("console");
  const f = formatter(await getLocale());
  const me = await getMe();
  if (!me?.is_staff) notFound();
  const items = unwrap(
    await call<{ items: OpsTask[] }>("GET", "/v1/ops/tasks", { personal: true, query: { limit: 50 } }),
  ).items;
  const open = items.filter((x) => x.status !== "done" && x.status !== "cancelled");
  if (open.length === 0)
    return (
      <Card>
        <EmptyState
          art="inbox"
          product={BRAND_ID}
          locale={f.locale}
          title={t("noTasks")}
          description={t("noTasksBody")}
        />
      </Card>
    );
  return (
    <ul className="space-y-4">
      {open.map((task) => (
        <li key={task.id}>
          <Card className="space-y-3 p-5" data-testid="ops-task">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="font-semibold">{t.has(`kinds.${task.kind}`) ? t(`kinds.${task.kind}`) : task.kind}</h2>
              <Status value={task.status} />
              {task.needs_two_person ? <Badge tone="info">{t("twoPerson")}</Badge> : null}
              {task.check?.environment ? <SandboxBadge environment={task.check.environment} /> : null}
              <span className="ms-auto text-xs text-muted">
                {t("sla")}: {f.dateTime(task.sla_due_at)}
              </span>
            </div>
            {task.claims && Object.keys(task.claims).length ? (
              <dl className="grid gap-2 text-sm sm:grid-cols-3">
                {Object.entries(task.claims).map(([k, v]) => (
                  <div key={k}>
                    <dt className="text-xs text-muted">{k}</dt>
                    <dd className="num-latin" dir="auto">
                      {typeof v === "object" ? JSON.stringify(v) : String(v)}
                    </dd>
                  </div>
                ))}
              </dl>
            ) : null}
            {task.proposal ? (
              <p className="text-sm">
                {t("proposal", { outcome: String((task.proposal as { outcome?: string }).outcome ?? "") })}
              </p>
            ) : null}
            <div className="flex flex-wrap items-start gap-3">
              {!task.assignee ? (
                <ActionButton size="sm" variant="outline" action={claimTask} fields={{ id: task.id }}>
                  {t("claim")}
                </ActionButton>
              ) : null}
              <DecisionForm task={task} me={me.id} />
            </div>
          </Card>
        </li>
      ))}
    </ul>
  );
}

export default async function OpsPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("console");
  return (
    <>
      <PageHeader title={t("opsTitle")} description={t("opsBody")} />
      <Suspense fallback={<SkeletonCards count={2} label={t("loading")} />}>
        <Tasks />
      </Suspense>
    </>
  );
}
