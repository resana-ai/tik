"use client";

import { ArrowRight, Check, Plus } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { OtpInput } from "@resana/ui/otp-input";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useState, useTransition } from "react";
import { CheckProgress } from "../check-progress";
import { AppLink } from "@/components/app-link";
import { Assurance, SandboxBadge, Status } from "@/components/status";
import { StepUp } from "@/components/step-up";
import { UploadField } from "@/components/upload-field";
import { confirmCheckOtp, startSelfCheck, universities, type CheckState } from "../actions";

type Kind = "degree" | "employment" | "certificate" | "reference";
type Phase = "form" | "consent" | "otp" | "waiting" | "done";
interface Referee {
  name: string;
  relationship: string;
  contact: string;
  company: string;
}

const blankReferee = (): Referee => ({ name: "", relationship: "manager", contact: "", company: "" });

/** A check of my own for the wallet: the details, a code that records my consent, then the sources answer. */
export function SelfCheckWizard({ type, lang }: { type: Kind; lang: "fa" | "en" }) {
  const t = useTranslations("selfCheck");
  const [phase, setPhase] = useState<Phase>("form");
  const [v, setV] = useState<Record<string, string>>({
    level: "bachelor",
    employment_type: "employee",
    method: "work_email",
  });
  const [accepted, setAccepted] = useState(false);
  const [files, setFiles] = useState<string[]>([]);
  const [referees, setReferees] = useState<Referee[]>([blankReferee(), blankReferee(), blankReferee()]);
  const [check, setCheck] = useState<CheckState | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<{ name_fa: string }[]>([]);
  const [pending, start] = useTransition();
  const set = (name: string) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setV((s) => ({ ...s, [name]: e.target.value }));

  useEffect(() => {
    let active = true;
    const timer = setTimeout(() => {
      if (type !== "degree" || (v.university ?? "").length < 2) setSuggestions([]);
      else
        void universities(v.university ?? "")
          .catch(() => [])
          .then((items) => {
            if (active) setSuggestions(items);
          });
    }, 250);
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [type, v.university]);

  const complete = useCallback((result: CheckState) => {
    setCheck(result);
    setPhase("done");
  }, []);

  const inputs = (): Record<string, unknown> => {
    if (type === "degree")
      return {
        degree: {
          university: v.university ?? "",
          level: v.level,
          field: v.field ?? "",
          graduation_year: Number(v.graduation_year ?? 0),
          degree_number: v.degree_number || null,
          document_file_ids: files.filter(Boolean),
          abroad: v.abroad === "on",
        },
      };
    if (type === "employment")
      return {
        employment: {
          employer: v.employer ?? "",
          title: v.title ?? "",
          period_from: v.period_from ?? "",
          period_to: v.current === "on" ? null : v.period_to || null,
          current: v.current === "on",
          employment_type: v.employment_type,
          method: v.method,
          work_email: v.method === "work_email" ? v.work_email : null,
          hr_contact: v.method === "employer_confirmation" ? v.hr_contact : null,
          document_file_ids: files.filter(Boolean),
        },
      };
    if (type === "certificate")
      return {
        certificate: {
          name: v.name ?? "",
          issuer: v.issuer ?? "",
          issued_on: v.issued_on ?? "",
          expires_on: v.expires_on || null,
          verification_ref: v.verification_ref || null,
          document_file_ids: files.filter(Boolean),
        },
      };
    return {};
  };

  const body = () => ({
    type,
    inputs: inputs(),
    accepted_consent: accepted,
    lang,
    ...(type === "reference" ? { referees: referees.filter((r) => r.name && r.contact) } : {}),
  });

  const submit = (token: string) =>
    start(async () => {
      setError(null);
      const result = await startSelfCheck(body(), token);
      if (!result.ok || !result.data) {
        setError(
          result.ok
            ? t("failed")
            : result.error.fields
              ? Object.entries(result.error.fields)
                  .map(([k, m]) => `${k}: ${m}`)
                  .join(" · ")
              : (result.error.detail ?? result.error.title),
        );
        setPhase("form");
        return;
      }
      setCheck(result.data);
      const needsCode = result.data.next === "otp" || result.data.next === "work_email_otp";
      setPhase(needsCode && result.data.challenge ? "otp" : "waiting");
    });

  const confirm = (value: string) =>
    start(async () => {
      if (!check?.challenge) return;
      const result = await confirmCheckOtp(check.id, check.challenge.challenge_id, value);
      if (!result.ok) {
        setError(t("badCode"));
        setCode("");
        return;
      }
      setError(null);
      setPhase("waiting");
    });

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      {error ? <Alert tone="danger">{error}</Alert> : null}
      {phase === "form" || phase === "consent" ? (
        <Card className="space-y-4 p-5">
          {type === "degree" ? (
            <>
              <Field label={t("university")} required>
                <Input list="unis" value={v.university ?? ""} onChange={set("university")} />
              </Field>
              <datalist id="unis">
                {suggestions.map((s) => (
                  <option key={s.name_fa} value={s.name_fa} />
                ))}
              </datalist>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label={t("level")}>
                  <NativeSelect value={v.level} onChange={set("level")}>
                    {["associate", "bachelor", "master", "doctorate", "professional_doctorate", "diploma"].map((l) => (
                      <option key={l} value={l}>
                        {t(`levels.${l}` as "levels.bachelor")}
                      </option>
                    ))}
                  </NativeSelect>
                </Field>
                <Field label={t("field")} required>
                  <Input value={v.field ?? ""} onChange={set("field")} />
                </Field>
                <Field label={t("graduationYear")} required>
                  <Input ltr inputMode="numeric" value={v.graduation_year ?? ""} onChange={set("graduation_year")} />
                </Field>
                <Field label={t("degreeNumber")} optional>
                  <Input ltr value={v.degree_number ?? ""} onChange={set("degree_number")} />
                </Field>
              </div>
              <CheckboxField
                label={t("abroad")}
                checked={v.abroad === "on"}
                onCheckedChange={(on) => setV((s) => ({ ...s, abroad: on === true ? "on" : "" }))}
              />
              <UploadField name="doc" label={t("documentOptional")} onFileId={(id) => setFiles(id ? [id] : [])} />
            </>
          ) : null}
          {type === "employment" ? (
            <>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label={t("employer")} required>
                  <Input value={v.employer ?? ""} onChange={set("employer")} />
                </Field>
                <Field label={t("title")} required>
                  <Input value={v.title ?? ""} onChange={set("title")} />
                </Field>
                <Field label={t("periodFrom")} required hint={t("dateHint")}>
                  <Input ltr placeholder="2022-03-01" value={v.period_from ?? ""} onChange={set("period_from")} />
                </Field>
                <Field label={t("periodTo")} hint={t("dateHint")}>
                  <Input ltr disabled={v.current === "on"} value={v.period_to ?? ""} onChange={set("period_to")} />
                </Field>
                <Field label={t("engagement")}>
                  <NativeSelect value={v.employment_type} onChange={set("employment_type")}>
                    {["employee", "contractor", "freelance", "intern"].map((x) => (
                      <option key={x} value={x}>
                        {t(`engagements.${x}` as "engagements.employee")}
                      </option>
                    ))}
                  </NativeSelect>
                </Field>
                <Field label={t("employmentMethod")}>
                  <NativeSelect value={v.method} onChange={set("method")}>
                    {["work_email", "employer_confirmation", "insurance_document", "client_document"].map((x) => (
                      <option key={x} value={x}>
                        {t(`methods.${x}` as "methods.work_email")}
                      </option>
                    ))}
                  </NativeSelect>
                </Field>
              </div>
              <CheckboxField
                label={t("current")}
                checked={v.current === "on"}
                onCheckedChange={(on) => setV((s) => ({ ...s, current: on === true ? "on" : "" }))}
              />
              {v.method === "work_email" ? (
                <Field label={t("workEmail")} hint={t("workEmailHint")}>
                  <Input ltr type="email" value={v.work_email ?? ""} onChange={set("work_email")} />
                </Field>
              ) : null}
              {v.method === "employer_confirmation" ? (
                <Field label={t("hrContact")} hint={t("hrHint")}>
                  <Input ltr value={v.hr_contact ?? ""} onChange={set("hr_contact")} />
                </Field>
              ) : null}
              {v.method === "insurance_document" || v.method === "client_document" ? (
                <UploadField name="doc" label={t("document")} onFileId={(id) => setFiles(id ? [id] : [])} />
              ) : null}
            </>
          ) : null}
          {type === "certificate" ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <Field label={t("certName")} required>
                <Input value={v.name ?? ""} onChange={set("name")} />
              </Field>
              <Field label={t("issuer")} required>
                <Input value={v.issuer ?? ""} onChange={set("issuer")} />
              </Field>
              <Field label={t("issuedOn")} required hint={t("dateHint")}>
                <Input ltr value={v.issued_on ?? ""} onChange={set("issued_on")} />
              </Field>
              <Field label={t("expiresOn")} hint={t("dateHint")}>
                <Input ltr value={v.expires_on ?? ""} onChange={set("expires_on")} />
              </Field>
              <Field label={t("verificationRef")} optional>
                <Input ltr value={v.verification_ref ?? ""} onChange={set("verification_ref")} />
              </Field>
              <UploadField name="doc" label={t("documentOptional")} onFileId={(id) => setFiles(id ? [id] : [])} />
            </div>
          ) : null}
          {type === "reference" ? (
            <div className="space-y-4">
              <p className="text-sm text-muted">{t("referencesHint")}</p>
              {referees.map((r, i) => (
                <fieldset key={i} className="grid gap-3 rounded-control border border-line p-3 sm:grid-cols-2">
                  <legend className="px-1 text-sm font-medium">{t("referee", { n: i + 1 })}</legend>
                  <Field label={t("refName")}>
                    <Input
                      value={r.name}
                      onChange={(e) =>
                        setReferees((all) => all.map((x, j) => (j === i ? { ...x, name: e.target.value } : x)))
                      }
                    />
                  </Field>
                  <Field label={t("refRelationship")}>
                    <NativeSelect
                      value={r.relationship}
                      onChange={(e) =>
                        setReferees((all) => all.map((x, j) => (j === i ? { ...x, relationship: e.target.value } : x)))
                      }
                    >
                      {["manager", "peer", "report", "client"].map((x) => (
                        <option key={x} value={x}>
                          {t(`relationships.${x}` as "relationships.manager")}
                        </option>
                      ))}
                    </NativeSelect>
                  </Field>
                  <Field label={t("refContact")} hint={t("refContactHint")}>
                    <Input
                      ltr
                      value={r.contact}
                      onChange={(e) =>
                        setReferees((all) => all.map((x, j) => (j === i ? { ...x, contact: e.target.value } : x)))
                      }
                    />
                  </Field>
                  <Field label={t("refCompany")} optional>
                    <Input
                      value={r.company}
                      onChange={(e) =>
                        setReferees((all) => all.map((x, j) => (j === i ? { ...x, company: e.target.value } : x)))
                      }
                    />
                  </Field>
                </fieldset>
              ))}
              {referees.length < 5 ? (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setReferees((all) => [...all, blankReferee()])}
                >
                  <Plus aria-hidden /> {t("addReferee")}
                </Button>
              ) : null}
            </div>
          ) : null}
          <CheckboxField
            label={t("consent")}
            description={t("consentBody")}
            checked={accepted}
            disabled={pending}
            onCheckedChange={(on) => {
              setAccepted(on === true);
              if (on !== true) setPhase("form");
            }}
          />
          {phase === "form" ? (
            <Button onClick={() => setPhase("consent")} disabled={!accepted}>
              <ArrowRight aria-hidden className="rtl:rotate-180" /> {t("continue")}
            </Button>
          ) : (
            <div className="space-y-2 border-t border-line pt-4">
              <p className="text-sm text-muted">{t("consentCode")}</p>
              <StepUp
                payload={{ purpose: "consent", self_check_type: type, lang }}
                onToken={submit}
                disabled={pending}
              />
            </div>
          )}
        </Card>
      ) : null}
      {phase === "otp" && check?.challenge ? (
        <Card className="space-y-4 p-5">
          <p>{t("codeSent", { to: check.challenge.destination_masked })}</p>
          <OtpInput
            value={code}
            onChange={setCode}
            onComplete={confirm}
            label={t("codeLabel")}
            invalid={Boolean(error)}
            disabled={pending}
          />
          <Button onClick={() => confirm(code)} loading={pending} disabled={code.length < 6}>
            <Check aria-hidden /> {t("confirm")}
          </Button>
        </Card>
      ) : null}
      {phase === "waiting" && check ? (
        <CheckProgress
          id={check.id}
          message={type === "reference" ? t("waitingReferences") : t("waiting")}
          onResult={complete}
        />
      ) : null}
      {phase === "done" && check ? (
        <Card className="space-y-3 p-5" data-testid="self-check-result">
          <div className="flex flex-wrap items-center gap-2">
            <Status value={check.result ?? check.status} />
            <Assurance value={check.assurance_level} />
            <SandboxBadge environment={check.environment} />
          </div>
          <p className="text-sm">{(lang === "en" ? check.explanation?.en : check.explanation?.fa) ?? t("doneBody")}</p>
          <Button asChild>
            <AppLink href="/wallet">{t("toWallet")}</AppLink>
          </Button>
        </Card>
      ) : null}
    </div>
  );
}
