"use client";

import { Check, Send } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { OtpInput } from "@resana/ui/otp-input";
import { useTranslations } from "next-intl";
import { useEffect, useRef, useState, useTransition } from "react";
import { startStepUp, verifyStepUp, type Challenge } from "@/lib/step-up-actions";

/**
 * A fresh one-time code before an action that exposes or changes something (consent, sharing,
 * export). The code is bound to the action's contents; the token it yields goes with the action.
 */
export function StepUp({
  payload,
  onToken,
  label,
  disabled = false,
}: {
  payload: Record<string, unknown>;
  onToken: (token: string) => void;
  label?: string;
  disabled?: boolean;
}) {
  const t = useTranslations("stepUp");
  const [challenge, setChallenge] = useState<Challenge | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [pending, start] = useTransition();
  const active = useRef(false);
  useEffect(() => {
    active.current = !disabled;
    return () => {
      active.current = false;
    };
  }, [disabled]);

  const send = () =>
    start(async () => {
      if (disabled || pending) return;
      setError(null);
      const result = await startStepUp(payload).catch(() => null);
      if (!active.current) return;
      if (result?.ok && result.data) {
        setChallenge(result.data);
        setCode("");
      } else setError(result && !result.ok ? (result.error.detail ?? result.error.title) : t("unavailable"));
    });

  const verify = (value: string) =>
    start(async () => {
      if (!challenge || disabled || pending) return;
      setError(null);
      const result = await verifyStepUp(challenge.challenge_id, value).catch(() => null);
      if (!active.current) return;
      if (result?.ok && result.data) onToken(result.data.step_up_token);
      else {
        setError(t(result ? "invalid" : "unavailable"));
        setCode("");
      }
    });

  if (!challenge) {
    return (
      <div className="space-y-2">
        <Button type="button" onClick={send} loading={pending} disabled={disabled}>
          <Send aria-hidden /> {label ?? t("send")}
        </Button>
        {error ? <Alert tone="danger">{error}</Alert> : null}
      </div>
    );
  }
  return (
    <div className="space-y-3" aria-live="polite">
      <p className="text-sm">{t("sentTo", { to: challenge.destination_masked })}</p>
      <OtpInput
        value={code}
        onChange={setCode}
        onComplete={verify}
        label={t("codeLabel")}
        invalid={Boolean(error)}
        disabled={pending || disabled}
      />
      {error ? <Alert tone="danger">{error}</Alert> : null}
      <div className="flex flex-wrap gap-2">
        <Button type="button" onClick={() => verify(code)} loading={pending} disabled={disabled || code.length < 6}>
          <Check aria-hidden /> {t("confirm")}
        </Button>
        <Button type="button" variant="ghost" onClick={send} disabled={disabled || pending}>
          <Send aria-hidden /> {t("resend")}
        </Button>
      </div>
    </div>
  );
}
