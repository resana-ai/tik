import { Alert } from "@resana/ui/alert";
import { Card } from "@resana/ui/card";
import { Input } from "@resana/ui/input";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CodeForm } from "@/components/code-form";
import { Field } from "@/components/field";
import { codeParam, ProblemAlert } from "@/components/problem";
import { Submit } from "@/components/submit";
import { call } from "@/lib/api";
import { readFlow } from "@/lib/flow";
import { formatter } from "@/lib/format";
import { respondHr, sendHrCode, verifyHrCode } from "../actions";

interface Confirmation {
  candidate_name?: string | null;
  employer?: string | null;
  claimed: { title?: string | null; period?: string | null; employment_type?: string | null };
  engagement_options: string[];
  expires_at: string;
  consent: { body: string };
}

const select = "h-10 w-full rounded-control border border-line-strong bg-surface px-3 text-sm";
const MONTHS = Array.from({ length: 12 }, (_, i) => String(i + 1));
const RESPONSES = ["confirmed", "corrected", "denied", "no_record"] as const;

export default async function HrPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; token: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  const q = await searchParams;
  const t = await getTranslations("hr");
  const f = formatter(locale);
  if (codeParam(q.done)) {
    return (
      <Alert tone="success" title={t("doneTitle")}>
        {t("doneBody")}
      </Alert>
    );
  }
  const answer = await call<Confirmation>("GET", `/v1/employment-confirmations/${token}`, {
    anonymous: true,
    query: { lang: locale },
  });
  if (!answer.ok || !answer.data) {
    return (
      <Alert tone="warning" title={t("goneTitle")}>
        {t("goneBody")}
      </Alert>
    );
  }
  const form = answer.data;
  const step = codeParam(q.step);
  const verified = step === "form" ? await readFlow("hr", token) : null;
  const sending = step === "code" ? await readFlow("hr-otp", token) : null;
  const header = (
    <Card tone="flow" className="space-y-2 p-5">
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <p>{t("question", { name: form.candidate_name ?? t("aPerson"), employer: form.employer ?? "" })}</p>
      <p className="text-sm text-muted">
        {t("oneMinute")} {t("validUntil", { date: f.date(form.expires_at) })}
      </p>
      <p className="text-sm">{t("onlyAsked")}</p>
    </Card>
  );
  if (step === "form" && verified?.data?.step_up) {
    return (
      <>
        {header}
        <ProblemAlert code={codeParam(q.error)} />
        <Card className="space-y-2 p-5">
          <p className="font-bold">{t("theyClaim")}</p>
          <ul className="space-y-1 text-sm">
            <li>
              {t("claimTitle")}: {form.claimed.title ?? "—"}
            </li>
            <li>
              {t("claimPeriod")}: <bdi dir="ltr">{form.claimed.period ?? "—"}</bdi>
            </li>
          </ul>
        </Card>
        <form action={respondHr} className="space-y-5">
          <input type="hidden" name="token" value={token} />
          <fieldset className="space-y-2">
            <legend className="font-bold">{t("yourAnswer")}</legend>
            {RESPONSES.map((value) => (
              <label
                key={value}
                className="flex min-h-12 items-center gap-3 rounded-control border border-line-strong px-3"
              >
                <input type="radio" name="response" value={value} required className="size-5" />
                {t(`responses.${value}` as "responses.confirmed")}
              </label>
            ))}
          </fieldset>
          <Card className="space-y-4 p-5">
            <p className="text-sm text-muted">{t("fillIfCorrected")}</p>
            <Field id="title" label={t("realTitle")}>
              <Input id="title" name="title" defaultValue={form.claimed.title ?? ""} />
            </Field>
            <fieldset className="grid grid-cols-2 gap-3">
              <legend className="mb-1 text-sm font-medium">{t("from")}</legend>
              <Input
                name="from_year"
                inputMode="numeric"
                maxLength={4}
                aria-label={t("year")}
                placeholder={t("year")}
                ltr
              />
              <select name="from_month" className={select} aria-label={t("month")}>
                {MONTHS.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </fieldset>
            <fieldset className="grid grid-cols-2 gap-3">
              <legend className="mb-1 text-sm font-medium">{t("to")}</legend>
              <Input
                name="to_year"
                inputMode="numeric"
                maxLength={4}
                aria-label={t("year")}
                placeholder={t("year")}
                ltr
              />
              <select name="to_month" className={select} aria-label={t("month")}>
                {MONTHS.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </fieldset>
            <Field id="engagement" label={t("engagement")}>
              <select id="engagement" name="engagement" className={select} defaultValue="">
                <option value="">—</option>
                {form.engagement_options.map((x) => (
                  <option key={x} value={x}>
                    {t(`engagements.${x}` as "engagements.employee")}
                  </option>
                ))}
              </select>
            </Field>
          </Card>
          <Alert tone="info" title={t("consentTitle")}>
            <span className="whitespace-pre-line">{form.consent.body}</span>
          </Alert>
          <Submit size="lg" block>
            {t("submit")}
          </Submit>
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
            action={verifyHrCode}
            hidden={{ token }}
            destination={sending.destination_masked}
            label={t("continue")}
            cancelHref={`/e/${token}`}
          />
        </Card>
      ) : (
        <Card className="space-y-4 p-5">
          <p className="text-sm">{t("beforeBody")}</p>
          <form action={sendHrCode}>
            <input type="hidden" name="token" value={token} />
            <Submit size="lg" block>
              {t("sendCode")}
            </Submit>
          </form>
        </Card>
      )}
    </>
  );
}
