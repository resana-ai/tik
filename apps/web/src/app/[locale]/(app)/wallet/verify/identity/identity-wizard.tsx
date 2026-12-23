"use client";

import { Check, Send } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { OtpInput } from "@resana/ui/otp-input";
import { Steps } from "@resana/ui/steps";
import { useTranslations } from "next-intl";
import { useCallback, useState, useTransition } from "react";
import { CheckProgress } from "../check-progress";
import { UploadField } from "@/components/upload-field";
import { AppLink } from "@/components/app-link";
import { Assurance, SandboxBadge, Status } from "@/components/status";
import { confirmIdentityOtp, identityFallback, startIdentity, type CheckState } from "../actions";

type Phase = "form" | "otp" | "waiting" | "done" | "fallback";

/** Identity for my wallet: national code and mobile, a code to that mobile, then the registry answer. */
export function IdentityWizard({ lang }: { lang: "fa" | "en" }) {
  const t = useTranslations("verifyIdentity");
  const [phase, setPhase] = useState<Phase>("form");
  const [check, setCheck] = useState<CheckState | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [accepted, setAccepted] = useState(false);
  const [code, setCode] = useState("");
  const [front, setFront] = useState("");
  const [back, setBack] = useState("");
  const [pending, start] = useTransition();
  const current = { form: 0, otp: 1, waiting: 2, done: 2, fallback: 1 }[phase];

  const complete = useCallback((result: CheckState) => {
    setCheck(result);
    setPhase(result.fallback_offered && result.result === "unable_to_verify" ? "fallback" : "done");
  }, []);

  const begin = () =>
    start(async () => {
      setError(null);
      const result = await startIdentity({
        national_id: fields.national_id ?? "",
        mobile: fields.mobile || undefined,
        name_en: fields.name_en || undefined,
        accepted_consent: accepted,
        lang,
      });
      if (!result.ok || !result.data) {
        setError(
          result.ok
            ? t("failed")
            : result.error.fields
              ? Object.values(result.error.fields).join(" ")
              : (result.error.detail ?? result.error.title),
        );
        return;
      }
      setCheck(result.data);
      setPhase(result.data.next === "otp" && result.data.challenge ? "otp" : "waiting");
    });

  const confirm = (value: string) =>
    start(async () => {
      if (!check?.challenge) return;
      setError(null);
      const result = await confirmIdentityOtp(check.id, check.challenge.challenge_id, value);
      if (!result.ok) {
        setError(t("badCode"));
        setCode("");
        return;
      }
      setPhase("waiting");
    });

  const fallback = () =>
    start(async () => {
      if (!check) return;
      setError(null);
      const result = await identityFallback(check.id, {
        national_id: fields.national_id ?? "",
        name_en: fields.name_en || undefined,
        card_front_file_id: front,
        card_back_file_id: back || undefined,
        accepted_consent: accepted,
        lang,
      });
      if (result.ok && result.data) {
        setCheck(result.data);
        setPhase("done");
      } else setError(result.ok ? t("failed") : (result.error.detail ?? result.error.title));
    });

  const set = (name: string) => (e: React.ChangeEvent<HTMLInputElement>) =>
    setFields((f) => ({ ...f, [name]: e.target.value }));

  return (
    <div className="mx-auto max-w-2xl space-y-6">
      <Steps
        locale={lang}
        current={current}
        steps={[
          { id: "form", label: t("stepForm") },
          { id: "otp", label: t("stepCode") },
          { id: "result", label: t("stepResult") },
        ]}
      />
      {error && phase !== "done" ? <Alert tone="danger">{error}</Alert> : null}
      {phase === "form" ? (
        <Card className="space-y-4 p-5">
          <Alert tone="info">{t("why")}</Alert>
          <Field label={t("nationalId")} required hint={t("nationalIdHint")}>
            <Input
              ltr
              inputMode="numeric"
              autoComplete="off"
              value={fields.national_id ?? ""}
              onChange={set("national_id")}
              maxLength={12}
            />
          </Field>
          <Field label={t("mobile")} required hint={t("mobileHint")}>
            <Input ltr inputMode="tel" autoComplete="tel" value={fields.mobile ?? ""} onChange={set("mobile")} />
          </Field>
          <Field label={t("nameEn")} optional hint={t("nameEnHint")}>
            <Input ltr autoComplete="off" value={fields.name_en ?? ""} onChange={set("name_en")} />
          </Field>
          <CheckboxField
            label={t("consent")}
            description={t("consentBody")}
            checked={accepted}
            onCheckedChange={(v) => setAccepted(v === true)}
          />
          <Button onClick={begin} loading={pending} disabled={!accepted || !fields.national_id}>
            <Send aria-hidden /> {t("send")}
          </Button>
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
        <CheckProgress identity id={check.id} message={t("waiting")} onResult={complete} />
      ) : null}
      {phase === "fallback" ? (
        <Card className="space-y-4 p-5">
          <Alert tone="warning" title={t("fallbackTitle")}>
            {t("fallbackBody")}
          </Alert>
          <UploadField name="front" label={t("cardFront")} kind="id_card" onFileId={(id) => setFront(id ?? "")} />
          <UploadField name="back" label={t("cardBack")} kind="id_card" onFileId={(id) => setBack(id ?? "")} />
          <Button onClick={fallback} loading={pending} disabled={!front || !accepted}>
            <Send aria-hidden /> {t("fallbackSend")}
          </Button>
        </Card>
      ) : null}
      {phase === "done" && check ? (
        <Card className="space-y-3 p-5" data-testid="identity-result">
          <div className="flex flex-wrap items-center gap-2">
            <Status value={check.result ?? check.status} />
            <Assurance value={check.assurance_level} />
            <SandboxBadge environment={check.environment} />
          </div>
          {check.environment === "sandbox" ? <Alert tone="warning">{t("sandbox")}</Alert> : null}
          <p className="text-sm">
            {(lang === "en" ? check.explanation?.en : check.explanation?.fa) ??
              t(check.result === "verified" ? "verified" : "pending")}
          </p>
          <Button asChild>
            <AppLink href="/wallet">{t("toWallet")}</AppLink>
          </Button>
        </Card>
      ) : null}
    </div>
  );
}
