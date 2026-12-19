import { ArrowLeft } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { Input } from "@resana/ui/input";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CodeForm } from "@/components/code-form";
import { DateSelects } from "@/components/date-selects";
import { Field } from "@/components/field";
import { PhotoInput } from "@/components/photo-input";
import { codeParam, ProblemAlert } from "@/components/problem";
import { Submit } from "@/components/submit";
import { Link } from "@/i18n/navigation";
import { call, hasSession } from "@/lib/api";
import { readFlow } from "@/lib/flow";
import { signIn } from "@/lib/nav";
import { confirmCheckCode, fulfillWithCredential, submitCheck } from "../../../actions";

interface Invite {
  request_id: string;
  organization: { name: string };
  checks: { id: string; type: string; status: string }[];
}
interface Credential {
  credential_id: string;
  type: string;
  title: string;
  status: string;
  assurance_level: string;
  expires_at?: string | null;
}

const select = "h-10 w-full rounded-control border border-line-strong bg-surface px-3 text-sm";
const LEVELS = ["bachelor", "master", "doctorate", "associate", "professional_doctorate", "diploma"];
const METHODS = ["work_email", "employer_confirmation", "insurance_document", "client_document"];
const ENGAGEMENTS = ["employee", "contractor", "freelance", "intern"];
const MONTHS = Array.from({ length: 12 }, (_, i) => String(i + 1));

export default async function CheckPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; token: string; checkId: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale, token, checkId } = await params;
  setRequestLocale(locale);
  const q = await searchParams;
  const path = `/c/${token}/checks/${checkId}`;
  const correcting = q.correction === "1";
  if (!(await hasSession())) return signIn(correcting ? `${path}?correction=1` : path);
  const t = await getTranslations("checkInput");
  const k = await getTranslations("kinds");
  const invite = await call<Invite>("GET", `/v1/candidate-invites/${token}`, {
    anonymous: true,
    query: { lang: locale },
  });
  const check = invite.data?.checks.find((c) => c.id === checkId);
  if (!invite.ok || !check)
    return (
      <Alert tone="warning" title={t("goneTitle")}>
        {t("goneBody")}
      </Alert>
    );
  const step = codeParam(q.step);
  const done = codeParam(q.done);
  const saved = step === "code" ? await readFlow("credential", checkId) : null;
  const sharing = saved?.data?.token === token && check.status === "awaiting_input" ? saved : null;
  const flow =
    step === "code" ? (sharing ?? (await readFlow("otp", checkId)) ?? (await readFlow("degree", checkId))) : null;
  const wallet = await call<{ items: Credential[] }>("GET", "/v1/me/credentials");
  const universities =
    check.type === "degree"
      ? ((
          await call<{ items: { name_fa: string; name_en: string }[] }>("GET", "/v1/universities", {
            anonymous: true,
            query: { limit: "50" },
          })
        ).data?.items ?? [])
      : [];
  const reusable = (wallet.data?.items ?? []).filter(
    (c) => c.type === (check.type === "reference" ? "reference_summary" : check.type) && c.status === "active",
  );
  const selected = reusable.find((c) => c.credential_id === sharing?.data?.credential_id);
  const recipient = invite.data?.organization.name ?? "";
  const back = (
    <Button asChild variant="ghost">
      <Link href={`/c/${token}`}>
        <ArrowLeft aria-hidden className="rtl:rotate-180" /> {t("back")}
      </Link>
    </Button>
  );

  if (done) {
    return (
      <>
        <Alert tone="success" title={t("doneTitle")}>
          {t(`next.${done}` as "next.queued")}
        </Alert>
        {back}
      </>
    );
  }
  if (check.status !== "awaiting_input" && !flow) {
    return (
      <>
        <Alert tone="info" title={k(check.type as "identity")}>
          {t("notNow")}
        </Alert>
        {back}
      </>
    );
  }
  return (
    <>
      <h1 className="text-xl font-bold">{t(`title.${check.type}` as "title.identity")}</h1>
      {correcting && check.status === "awaiting_input" ? (
        <Alert tone="info">
          {locale === "fa"
            ? "اطلاعات این مورد ناقص است. آن را در همین صفحه تکمیل یا اصلاح کنید. مدارک را با ایمیل یا پیامک نفرستید."
            : "Evidence for this check is incomplete. Complete or correct it here. Keep documents out of email and text messages."}
        </Alert>
      ) : null}
      <ProblemAlert code={codeParam(q.error)} />
      {sharing && !selected ? (
        <Alert tone="warning" title={t("goneTitle")}>
          {t("goneBody")}
        </Alert>
      ) : flow?.challenge_id ? (
        <Card className="space-y-3 p-5">
          {sharing && selected ? (
            <>
              <p>{t("reuseCode", { title: selected.title, organization: recipient })}</p>
              <p>{t(`disclosure.${check.type}` as "disclosure.identity")}</p>
            </>
          ) : (
            <p>{flow.kind === "degree" ? t("degreeCode") : t("otpCode")}</p>
          )}
          <CodeForm
            action={confirmCheckCode}
            hidden={{ token, check_id: checkId }}
            destination={flow.destination_masked}
            label={t("confirm")}
            cancelHref={path}
          />
        </Card>
      ) : (
        <>
          {reusable.length > 0 ? (
            <Card tone="flow" className="space-y-3 p-5">
              <h2 className="font-bold">{t("reuseTitle")}</h2>
              <p className="text-sm">{t("reuseBody", { organization: recipient })}</p>
              <p className="text-sm">{t(`disclosure.${check.type}` as "disclosure.identity")}</p>
              {reusable.map((c) => (
                <form key={c.credential_id} action={fulfillWithCredential}>
                  <input type="hidden" name="token" value={token} />
                  <input type="hidden" name="check_id" value={checkId} />
                  <input type="hidden" name="credential_id" value={c.credential_id} />
                  <Submit variant="outline" block>
                    {t("reuse", { title: c.title })}
                  </Submit>
                </form>
              ))}
            </Card>
          ) : null}
          <Card className="p-5">
            <form action={submitCheck} encType="multipart/form-data" className="space-y-4">
              <input type="hidden" name="token" value={token} />
              <input type="hidden" name="check_id" value={checkId} />
              <input type="hidden" name="type" value={check.type} />
              {check.type === "identity" ? (
                <>
                  <p className="text-sm text-muted">{t("identityIntro")}</p>
                  <Field id="national_id" label={t("nationalId")} hint={t("nationalIdHint")}>
                    <Input
                      id="national_id"
                      name="national_id"
                      inputMode="numeric"
                      autoComplete="off"
                      required
                      maxLength={16}
                      ltr
                      aria-describedby="national_id-hint"
                    />
                  </Field>
                  <Field id="mobile" label={t("mobile")} hint={t("mobileHint")}>
                    <Input
                      id="mobile"
                      name="mobile"
                      type="tel"
                      inputMode="tel"
                      autoComplete="tel"
                      aria-describedby="mobile-hint"
                    />
                  </Field>
                  <Field id="name_en" label={t("nameEn")} hint={t("nameEnHint")}>
                    <Input id="name_en" name="name_en" autoComplete="off" ltr />
                  </Field>
                  <PhotoInput name="card_front" label={t("cardFront")} />
                  <PhotoInput name="card_back" label={t("cardBack")} />
                </>
              ) : null}
              {check.type === "degree" ? (
                <>
                  <Field id="university" label={t("university")}>
                    <Input id="university" name="university" required list="universities" autoComplete="off" />
                    <datalist id="universities">
                      {universities.map((u) => (
                        <option key={u.name_fa} value={locale === "en" ? u.name_en : u.name_fa} />
                      ))}
                    </datalist>
                  </Field>
                  <Field id="level" label={t("level")}>
                    <select id="level" name="level" className={select} defaultValue="bachelor">
                      {LEVELS.map((l) => (
                        <option key={l} value={l}>
                          {t(`levels.${l}` as "levels.bachelor")}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field id="field" label={t("field")}>
                    <Input id="field" name="field" required />
                  </Field>
                  <Field id="graduation_year" label={t("graduationYear")} hint={t("jalaliHint")}>
                    <Input id="graduation_year" name="graduation_year" inputMode="numeric" required maxLength={4} ltr />
                  </Field>
                  <Field id="degree_number" label={t("degreeNumber")}>
                    <Input id="degree_number" name="degree_number" ltr />
                  </Field>
                  <label className="flex items-center gap-3 text-sm">
                    <input type="checkbox" name="abroad" className="size-5" /> {t("abroad")}
                  </label>
                  <PhotoInput name="document" label={t("degreeDocument")} required />
                  <Alert tone="info">{t("authorizationNote")}</Alert>
                </>
              ) : null}
              {check.type === "employment" ? (
                <>
                  <Field id="employer" label={t("employer")}>
                    <Input id="employer" name="employer" required />
                  </Field>
                  <Field id="title" label={t("jobTitle")}>
                    <Input id="title" name="title" required />
                  </Field>
                  <fieldset className="grid grid-cols-2 gap-3">
                    <legend className="mb-1 text-sm font-medium">{t("from")}</legend>
                    <Input
                      name="from_year"
                      inputMode="numeric"
                      maxLength={4}
                      placeholder={t("year")}
                      aria-label={t("year")}
                      required
                      ltr
                    />
                    <select name="from_month" className={select} aria-label={t("month")} defaultValue="1">
                      {MONTHS.map((m) => (
                        <option key={m} value={m}>
                          {m}
                        </option>
                      ))}
                    </select>
                  </fieldset>
                  <label className="flex items-center gap-3 text-sm">
                    <input type="checkbox" name="current" className="size-5" /> {t("current")}
                  </label>
                  <fieldset className="grid grid-cols-2 gap-3">
                    <legend className="mb-1 text-sm font-medium">{t("to")}</legend>
                    <Input
                      name="to_year"
                      inputMode="numeric"
                      maxLength={4}
                      placeholder={t("year")}
                      aria-label={t("year")}
                      ltr
                    />
                    <select name="to_month" className={select} aria-label={t("month")} defaultValue="1">
                      {MONTHS.map((m) => (
                        <option key={m} value={m}>
                          {m}
                        </option>
                      ))}
                    </select>
                  </fieldset>
                  <Field id="employment_type" label={t("engagement")}>
                    <select id="employment_type" name="employment_type" className={select} defaultValue="employee">
                      {ENGAGEMENTS.map((x) => (
                        <option key={x} value={x}>
                          {t(`engagements.${x}` as "engagements.employee")}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field id="method" label={t("method")}>
                    <select id="method" name="method" className={select} defaultValue="work_email">
                      {METHODS.map((x) => (
                        <option key={x} value={x}>
                          {t(`methods.${x}` as "methods.work_email")}
                        </option>
                      ))}
                    </select>
                  </Field>
                  <Field id="work_email" label={t("workEmail")} hint={t("workEmailHint")}>
                    <Input id="work_email" name="work_email" type="email" autoComplete="email" />
                  </Field>
                  <Field id="hr_contact" label={t("hrContact")} hint={t("hrHint")}>
                    <Input id="hr_contact" name="hr_contact" ltr />
                  </Field>
                  <PhotoInput name="document" label={t("employmentDocument")} />
                </>
              ) : null}
              {check.type === "certificate" ? (
                <>
                  <Field id="name" label={t("certName")}>
                    <Input id="name" name="name" required />
                  </Field>
                  <Field id="issuer" label={t("issuer")}>
                    <Input id="issuer" name="issuer" required />
                  </Field>
                  <Field id="issued_on" label={t("issuedOn")}>
                    <DateSelects id="issued_on" name="issued_on" locale={locale} required from={-60} to={0} />
                  </Field>
                  <Field id="expires_on" label={t("expiresOn")}>
                    <DateSelects id="expires_on" name="expires_on" locale={locale} from={0} to={20} />
                  </Field>
                  <Field id="verification_ref" label={t("verificationRef")} hint={t("verificationRefHint")}>
                    <Input id="verification_ref" name="verification_ref" ltr />
                  </Field>
                  <PhotoInput name="document" label={t("certDocument")} />
                </>
              ) : null}
              <Submit size="lg" block>
                {t("send")}
              </Submit>
            </form>
          </Card>
          {back}
        </>
      )}
    </>
  );
}
