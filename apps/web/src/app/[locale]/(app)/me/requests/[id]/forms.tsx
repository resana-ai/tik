"use client";

import { Field } from "@resana/ui/field";
import { NativeSelect } from "@resana/ui/select";
import { Textarea } from "@resana/ui/input";
import { useTranslations } from "next-intl";
import { Refine } from "@/components/refine";
import { ActionForm, SubmitButton } from "@/components/action-form";
import { UploadField } from "@/components/upload-field";
import { openDispute, respondNotice } from "../../actions";

/** What the candidate says before a negative decision; it joins the next report version. */
export function NoticeResponse({ noticeId }: { noticeId: string }) {
  const t = useTranslations("me");
  return (
    <ActionForm action={respondNotice} success={t("noticeSent")} className="space-y-3">
      <input type="hidden" name="notice_id" value={noticeId} />
      <Field label={t("noticeField")}>
        <Textarea name="response" rows={3} required minLength={3} maxLength={3000} />
      </Field>
      <Refine target="response" surface="notice-response" field="A candidate's answer to a notice" />
      <SubmitButton>{t("noticeSubmit")}</SubmitButton>
    </ActionForm>
  );
}

/** Dispute a result: two Tik people decide, the status shows in the report meanwhile. */
export function DisputeForm({ checks }: { checks: { id: string; label: string }[] }) {
  const t = useTranslations("me");
  if (checks.length === 0) return null;
  return (
    <ActionForm action={openDispute} success={t("disputeSent")} reset className="space-y-3">
      <Field label={t("disputeCheck")}>
        <NativeSelect name="check_id">
          {checks.map((c) => (
            <option key={c.id} value={c.id}>
              {c.label}
            </option>
          ))}
        </NativeSelect>
      </Field>
      <Field label={t("disputeReason")}>
        <Textarea name="reason" rows={3} required minLength={10} maxLength={2000} />
      </Field>
      <Refine target="reason" surface="dispute" field="Why a check result is wrong" />
      <UploadField name="evidence" label={t("disputeEvidence")} />
      <SubmitButton variant="outline">{t("disputeSubmit")}</SubmitButton>
    </ActionForm>
  );
}
