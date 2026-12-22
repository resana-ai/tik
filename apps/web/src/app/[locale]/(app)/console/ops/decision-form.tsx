"use client";

import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { NativeSelect } from "@resana/ui/select";
import { useTranslations } from "next-intl";
import { ActionForm, SubmitButton } from "@/components/action-form";
import type { OpsTask } from "@/lib/types";
import { decideTask } from "../actions";

const OUTCOMES: Record<string, string[]> = {
  hr_contact_discovery: ["found", "unable_to_verify"],
  domain_confirmation: ["verified", "unable_to_verify"],
  fraud_review: ["clear", "exclude"],
  consent_text_release: ["approve"],
  questionnaire_release: ["approve"],
  key_revocation: ["approve"],
};
const RESULT_OUTCOMES = ["verified", "discrepancy", "not_verified", "unable_to_verify"];

/** A decision on a manual task; a negative result waits for a second person to repeat it. */
export function DecisionForm({ task, me }: { task: OpsTask; me: string }) {
  const t = useTranslations("console");
  const outcomes = OUTCOMES[task.kind] ?? RESULT_OUTCOMES;
  const proposal = (task.proposal ?? {}) as Record<string, string>;
  const waitingForOther = task.status === "awaiting_second_approval" && proposal.by === me;
  return (
    <ActionForm action={decideTask} success={t("decided")} className="flex min-w-72 flex-1 flex-col gap-3">
      <input type="hidden" name="id" value={task.id} />
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label={t("outcome")}>
          <NativeSelect name="outcome" defaultValue={proposal.outcome ?? outcomes[0]}>
            {outcomes.map((o) => (
              <option key={o} value={o}>
                {t.has(`outcomes.${o}`) ? t(`outcomes.${o}`) : o}
              </option>
            ))}
          </NativeSelect>
        </Field>
        {task.kind === "hr_contact_discovery" ? (
          <Field label={t("contact")}>
            <Input name="contact" type="email" ltr defaultValue={proposal.contact} />
          </Field>
        ) : null}
        {task.kind === "domain_confirmation" ? (
          <Field label={t("domain")}>
            <Input name="domain" ltr defaultValue={proposal.domain} />
          </Field>
        ) : null}
      </div>
      <Field label={t("reason")}>
        <Textarea name="reason" rows={2} required />
      </Field>
      {waitingForOther ? <p className="text-xs text-muted">{t("waitingSecond")}</p> : null}
      <SubmitButton size="sm" disabled={waitingForOther}>
        {task.status === "awaiting_second_approval" ? t("approveSecond") : t("decide")}
      </SubmitButton>
    </ActionForm>
  );
}
