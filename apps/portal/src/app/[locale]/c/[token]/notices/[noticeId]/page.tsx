import { ArrowLeft } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { codeParam, ProblemAlert } from "@/components/problem";
import { Submit } from "@/components/submit";
import { call, hasSession } from "@/lib/api";
import { env } from "@/lib/env";
import { formatter } from "@/lib/format";
import { signIn } from "@/lib/nav";
import { answerNotice } from "../../../actions";

interface Notice {
  id: string;
  request_id: string;
  status: string;
  responded: boolean;
  sent_at: string;
  response_due_at: string;
  check_ids: string[];
  message?: string | null;
  organization?: string | null;
}

export default async function NoticePage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; token: string; noticeId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale, token, noticeId } = await params;
  setRequestLocale(locale);
  const q = await searchParams;
  const path = `/c/${token}/notices/${noticeId}`;
  if (!(await hasSession())) return signIn(path);
  const t = await getTranslations("notice");
  const f = formatter(locale);
  const answer = await call<Notice>("GET", `/v1/candidate-notices/${noticeId}`);
  if (answer.status === 401) return signIn(path);
  if (!answer.ok || !answer.data || answer.data.id !== noticeId)
    return (
      <Alert tone="warning" title={t("goneTitle")}>
        {t("goneBody")}
      </Alert>
    );
  const notice = answer.data;
  const open = notice.status === "sent" && !notice.responded;
  const sent = notice.status === "responded" && notice.responded;
  // A notice token cannot reopen the invitation. Use the signed-in candidate's copy.
  const web = env().WEB_URL.replace(/\/+$/, "");
  const back = `${web}${locale === "en" ? "/en" : ""}/me/requests/${encodeURIComponent(notice.request_id)}`;
  return (
    <>
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <ProblemAlert code={codeParam(q.error)} />
      {sent ? <Alert tone="success">{t("sent")}</Alert> : null}
      <Card className="space-y-2 p-5">
        <p>{t("body", { date: f.date(notice.response_due_at) })}</p>
        {notice.message ? <p className="rounded-control bg-sunken p-3 text-sm">{notice.message}</p> : null}
      </Card>
      {open ? (
        <Card className="p-5">
          <form action={answerNotice} className="space-y-4">
            <input type="hidden" name="token" value={token} />
            <input type="hidden" name="notice_id" value={noticeId} />
            <label htmlFor="response" className="text-sm font-medium">
              {t("yourWords")}
            </label>
            <textarea
              id="response"
              name="response"
              required
              minLength={3}
              maxLength={3000}
              rows={7}
              className="w-full rounded-control border border-line-strong bg-surface p-3 text-sm"
            />
            <p className="text-xs text-muted">{t("hint")}</p>
            <Submit size="lg" block>
              {t("send")}
            </Submit>
          </form>
        </Card>
      ) : !sent ? (
        <Alert tone="info">{t("closed")}</Alert>
      ) : null}
      <Button asChild variant="ghost">
        <a href={back} referrerPolicy="no-referrer" rel="noreferrer">
          <ArrowLeft aria-hidden className="rtl:rotate-180" /> {t("back")}
        </a>
      </Button>
    </>
  );
}
