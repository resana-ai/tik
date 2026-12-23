"use client";

import { ListChecks } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { Textarea } from "@resana/ui/input";
import { useLocale, useTranslations } from "next-intl";
import { CredentialImport, DownloadReceipt } from "@/components/workbench";
import { useState, useTransition } from "react";
import { verifyCredential, type VerifyResult } from "./actions";

export function VerifyForm() {
  const t = useTranslations("verifyPage");
  const [text, setText] = useState("");
  const [result, setResult] = useState<VerifyResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const fa = useLocale() === "fa";
  const [checkedAt, setCheckedAt] = useState("");
  function update(value: string) {
    setText(value);
    setError(null);
    setResult(null);
  }
  const submit = () =>
    start(async () => {
      setError(null);
      const out = await verifyCredential(text);
      setCheckedAt(new Date().toISOString());
      if (out.error) {
        setResult(null);
        setError(t(`errors.${out.error}` as "errors.failed"));
      } else setResult(out.result ?? null);
    });
  return (
    <div className="space-y-4">
      <CredentialImport fa={fa} onChange={update} busy={pending} filled={!!text} />
      <label htmlFor="cred" className="block text-sm font-medium">
        {t("label")}
      </label>
      <Textarea
        id="cred"
        rows={6}
        dir="ltr"
        disabled={pending}
        value={text}
        onChange={(e) => update(e.target.value)}
        className="font-mono text-xs"
      />
      <Button onClick={submit} loading={pending} disabled={!text.trim()}>
        <ListChecks aria-hidden /> {t("check")}
      </Button>
      {error ? <Alert tone="danger">{error}</Alert> : null}
      {result ? (
        <Card className="space-y-3 p-5" aria-live="polite" data-testid="verify-result">
          <div className="flex flex-wrap items-center gap-2">
            <Badge tone={result.ok ? "success" : "warning"}>{result.ok ? t("ok") : t("notOk")}</Badge>
            {result.environment === "sandbox" ? <Badge tone="warning">{t("sandbox")}</Badge> : null}
          </div>
          <ul className="space-y-1 text-sm">
            <li>
              {t("signature")}: {result.signature?.valid ? t("valid") : t("invalid")}
            </li>
            <li>
              {t("issuer")}:{" "}
              <span className="num-latin" dir="ltr">
                {result.issuer?.did ?? "—"}
              </span>{" "}
              ({result.issuer?.trusted ? t("trusted") : t("untrusted")})
            </li>
            <li>
              {t("expiry")}: {result.expiry ? (result.expiry.valid ? t("valid") : t("expired")) : "—"}
            </li>
            {Object.entries(result.status ?? {}).map(([purpose, state]) => (
              <li key={purpose}>
                {t(`status.${purpose}` as "status.revocation")}:{" "}
                {state === "valid" ? t("valid") : state === "set" ? t("revoked") : t("unknown")}
              </li>
            ))}
          </ul>
          {Object.keys(result.disclosed_claims ?? {}).length ? (
            <dl className="grid gap-2 sm:grid-cols-2">
              {Object.entries(result.disclosed_claims ?? {}).map(([k, v]) => (
                <div key={k}>
                  <dt className="text-xs text-muted">{k}</dt>
                  <dd className="num-latin text-sm" dir="auto">
                    {typeof v === "object" ? JSON.stringify(v) : String(v)}
                  </dd>
                </div>
              ))}
            </dl>
          ) : null}
          <DownloadReceipt result={result} checkedAt={checkedAt} fa={fa} />
        </Card>
      ) : null}
    </div>
  );
}
