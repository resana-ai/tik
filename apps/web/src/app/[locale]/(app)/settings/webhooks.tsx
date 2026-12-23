"use client";

import { Badge } from "@resana/ui/badge";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { useTranslations } from "next-intl";
import { ActionButton, ActionForm, SubmitButton } from "@/components/action-form";
import { createWebhook, deleteWebhook, testWebhook } from "./actions";

/** Subscriptions an ATS can use: ids only, signed by Core; personal wallet events never appear here. */
export function Webhooks({
  hooks,
  eventTypes,
}: {
  hooks: { id: string; url: string; events: string[]; status?: string }[];
  eventTypes: string[];
}) {
  const t = useTranslations("settings");
  return (
    <div className="space-y-4">
      <SectionTitle className="text-lg font-semibold">{t("webhooks")}</SectionTitle>
      <p className="text-sm text-muted">{t("webhooksBody")}</p>
      {hooks.length === 0 ? <p className="text-sm text-muted">{t("noWebhooks")}</p> : null}
      <ul className="divide-y divide-line">
        {hooks.map((hook) => (
          <li key={hook.id} className="flex flex-wrap items-center gap-3 py-3">
            <span className="min-w-0 flex-1 truncate num-latin" dir="ltr">
              {hook.url}
            </span>
            <Badge>{t("eventCount", { count: hook.events?.length ?? 0 })}</Badge>
            <ActionButton
              size="sm"
              variant="outline"
              action={testWebhook}
              fields={{ id: hook.id }}
              success={t("testSent")}
            >
              {t("test")}
            </ActionButton>
            <ActionButton
              size="sm"
              variant="ghost"
              action={deleteWebhook}
              fields={{ id: hook.id }}
              confirm={{ title: t("deleteHook"), label: t("delete"), tone: "danger" }}
            >
              {t("delete")}
            </ActionButton>
          </li>
        ))}
      </ul>
      <ActionForm
        action={createWebhook}
        success={t("hookCreated")}
        reset
        className="space-y-3 border-t border-line pt-4"
      >
        <Field label={t("hookUrl")} required>
          <Input name="url" type="url" ltr required placeholder="https://" />
        </Field>
        <fieldset className="grid gap-2 sm:grid-cols-2">
          <legend className="mb-1 text-sm font-medium">{t("hookEvents")}</legend>
          {eventTypes.map((type) => (
            <CheckboxField
              key={type}
              name="events"
              value={type}
              label={
                <span className="num-latin" dir="ltr">
                  {type}
                </span>
              }
              defaultChecked
            />
          ))}
        </fieldset>
        <SubmitButton variant="outline">{t("addHook")}</SubmitButton>
      </ActionForm>
    </div>
  );
}
