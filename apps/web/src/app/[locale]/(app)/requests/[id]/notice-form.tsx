"use client";

import { Card } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input, Textarea } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { useTranslations } from "next-intl";
import { Refine } from "@/components/refine";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { sendNotice } from "../actions";

/** Before a negative decision the candidate gets a notice and days to explain; the text joins the next report. */
export function NoticeForm({ requestId, checks }: { requestId: string; checks: { id: string; label: string }[] }) {
  const t = useTranslations("request");
  return (
    <Card className="p-5">
      <SectionTitle className="text-lg font-semibold">{t("noticeTitle")}</SectionTitle>
      <p className="mb-4 mt-1 text-sm text-muted">{t("noticeBody")}</p>
      <ActionForm action={sendNotice} success={t("noticeSent")} reset className="space-y-4">
        <input type="hidden" name="id" value={requestId} />
        <fieldset className="space-y-2">
          <legend className="sr-only">{t("noticeChecks")}</legend>
          {checks.map((c) => (
            <CheckboxField key={c.id} name="check_ids" value={c.id} label={c.label} defaultChecked />
          ))}
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-[8rem_1fr]">
          <Field label={t("noticeDays")}>
            <Input name="response_days" type="number" min={3} max={30} defaultValue={7} ltr />
          </Field>
          <Field label={t("noticeMessage")} optional>
            <Textarea name="message" rows={2} maxLength={1000} />
          </Field>
        </div>
        <Refine target="message" surface="adverse-notice" field="Notice to a candidate before a negative decision" />
        <SubmitButton variant="outline">{t("noticeSend")}</SubmitButton>
      </ActionForm>
    </Card>
  );
}
