import { X } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CodeForm } from "@/components/code-form";
import { DeviceId } from "@/components/device-id";
import { codeParam, ProblemAlert } from "@/components/problem";
import { Submit } from "@/components/submit";
import { call } from "@/lib/api";
import { readFlow } from "@/lib/flow";
import { formatter } from "@/lib/format";
import { declineReferee, sendRefereeCode, submitReferee, verifyRefereeCode } from "../actions";

type Localized = string | { fa?: string; en?: string };
interface Question {
  id: string;
  kind: "scale" | "text" | "choice";
  required?: boolean;
  max_length?: number;
  text: Localized;
  labels?: Record<string, Localized> | { fa?: Record<string, string>; en?: Record<string, string> };
  options?: { value: string; label: Localized }[];
}
interface Referee {
  status: string;
  candidate_name?: string | null;
  organization?: string | null;
  readers: "organization" | "candidate_wallet_summary";
  relationship: string;
  contact_masked?: string | null;
  questionnaire: { questions: Question[] };
  consent: { body: string };
  draft: Record<string, unknown>;
  expires_at: string;
}

const pick = (value: Localized | undefined, locale: string): string =>
  typeof value === "string" ? value : ((locale === "en" ? value?.en : value?.fa) ?? value?.fa ?? value?.en ?? "");

export default async function RefereePage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; token: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  const q = await searchParams;
  const t = await getTranslations("referee");
  const f = formatter(locale);
  const answer = await call<Referee>("GET", `/v1/reference-invites/${token}`, {
    anonymous: true,
    query: { lang: locale },
  });
  const done = codeParam(q.done);
  if (done === "submitted" || done === "declined") {
    return (
      <Alert tone="success" title={t(`finished.${done}.title` as "finished.submitted.title")}>
        {t(`finished.${done}.body` as "finished.submitted.body")}
      </Alert>
    );
  }
  if (!answer.ok || !answer.data) {
    return (
      <Alert tone="warning" title={t("goneTitle")}>
        {t("goneBody")}
      </Alert>
    );
  }
  const referee = answer.data;
  const step = codeParam(q.step);
  const verified = step === "form" ? await readFlow("referee", token) : null;
  const sending = step === "code" ? await readFlow("referee-otp", token) : null;
  const who = referee.candidate_name ?? t("aCandidate");
  const header = (
    <Card tone="flow" className="space-y-2 p-5">
      <h1 className="text-xl font-bold">{t("title", { name: who })}</h1>
      <p>{referee.organization ? t("askedBy", { org: referee.organization }) : t("askedByCandidate")}</p>
      <p className="text-sm text-muted">
        {t("fiveMinutes")} {t("validUntil", { date: f.date(referee.expires_at) })}
      </p>
      <p className="text-sm">{referee.readers === "organization" ? t("readersOrg") : t("readersCandidate")}</p>
    </Card>
  );

  if (step === "form" && verified?.data?.step_up) {
    const draft = referee.draft ?? {};
    return (
      <>
        {header}
        <ProblemAlert code={codeParam(q.error)} />
        {done === "draft" ? <Alert tone="success">{t("draftSaved")}</Alert> : null}
        <form action={submitReferee} className="space-y-5">
          <input type="hidden" name="token" value={token} />
          <DeviceId />
          {referee.questionnaire.questions.map((question, index) => {
            const name = `q_${question.id}`;
            const value = draft[question.id];
            const labelOf = (n: string) => {
              const labels = question.labels as Record<string, Localized> | undefined;
              const direct = labels?.[locale] as Record<string, string> | undefined;
              return direct?.[n] ?? "";
            };
            return (
              <Card key={question.id} className="space-y-3 p-5">
                <input type="hidden" name={`kind_${question.id}`} value={question.kind} />
                <fieldset className="space-y-3">
                  <legend className="font-medium">
                    {f.digits(index + 1)}. {pick(question.text, locale)}
                    {question.required ? (
                      <span aria-hidden className="text-danger-fg">
                        {" "}
                        *
                      </span>
                    ) : null}
                  </legend>
                  {question.kind === "scale" ? (
                    <div className="grid grid-cols-5 gap-2" role="radiogroup">
                      {[1, 2, 3, 4, 5].map((n) => (
                        <label
                          key={n}
                          className="flex min-h-12 cursor-pointer flex-col items-center justify-center rounded-control border border-line-strong text-lg has-[:checked]:border-product-strong has-[:checked]:bg-product-soft"
                        >
                          <input
                            type="radio"
                            name={name}
                            value={n}
                            defaultChecked={Number(value) === n}
                            required={question.required}
                            className="sr-only"
                          />
                          {f.digits(n)}
                        </label>
                      ))}
                      <p className="col-span-5 flex justify-between text-xs text-muted">
                        <span>{labelOf("1")}</span>
                        <span>{labelOf("5")}</span>
                      </p>
                    </div>
                  ) : null}
                  {question.kind === "text" ? (
                    <textarea
                      name={name}
                      rows={4}
                      maxLength={question.max_length ?? 600}
                      required={question.required}
                      defaultValue={typeof value === "string" ? value : ""}
                      className="w-full rounded-control border border-line-strong bg-surface p-3 text-sm"
                      aria-label={pick(question.text, locale)}
                    />
                  ) : null}
                  {question.kind === "choice" ? (
                    <div className="space-y-2">
                      {question.options?.map((option) => (
                        <label
                          key={option.value}
                          className="flex min-h-12 items-center gap-3 rounded-control border border-line-strong px-3"
                        >
                          <input
                            type="radio"
                            name={name}
                            value={option.value}
                            defaultChecked={value === option.value}
                            required={question.required}
                            className="size-5"
                          />
                          {pick(option.label, locale)}
                        </label>
                      ))}
                    </div>
                  ) : null}
                </fieldset>
              </Card>
            );
          })}
          <Alert tone="info" title={t("consentTitle")}>
            <span className="whitespace-pre-line">{referee.consent.body}</span>
          </Alert>
          <label className="flex min-h-12 items-start gap-3 rounded-control border border-line p-3">
            <input type="checkbox" name="consent" required className="mt-1 size-6" />
            <span>{t("consent")}</span>
          </label>
          {referee.readers === "candidate_wallet_summary" ? (
            <label className="flex min-h-12 items-start gap-3 rounded-control border border-line p-3">
              <input type="checkbox" name="share_summary_consent" className="mt-1 size-6" />
              <span>{t("shareSummary")}</span>
            </label>
          ) : null}
          <div className="flex flex-col gap-2">
            <Submit size="lg" block name="intent" value="submit">
              {t("submit")}
            </Submit>
            <Submit variant="outline" block name="intent" value="draft" formNoValidate>
              {t("saveDraft")}
            </Submit>
          </div>
        </form>
      </>
    );
  }

  return (
    <>
      {header}
      <ProblemAlert code={codeParam(q.error)} />
      {step === "code" && sending?.challenge_id ? (
        <Card className="space-y-3 p-5">
          <h2 className="font-bold">{t("codeTitle")}</h2>
          <CodeForm
            action={verifyRefereeCode}
            hidden={{ token }}
            destination={sending.destination_masked}
            label={t("continue")}
            cancelHref={`/r/${token}`}
          />
        </Card>
      ) : (
        <Card className="space-y-4 p-5">
          <h2 className="font-bold">{t("beforeTitle")}</h2>
          <p className="text-sm">{t("beforeBody", { contact: referee.contact_masked ?? "" })}</p>
          <form action={sendRefereeCode}>
            <input type="hidden" name="token" value={token} />
            <Submit size="lg" block>
              {t("sendCode")}
            </Submit>
          </form>
          <form action={declineReferee}>
            <input type="hidden" name="token" value={token} />
            <Button type="submit" variant="ghost" block>
              <X aria-hidden /> {t("decline")}
            </Button>
          </form>
          <p className="text-xs text-muted">{t("declineNote")}</p>
        </Card>
      )}
    </>
  );
}
