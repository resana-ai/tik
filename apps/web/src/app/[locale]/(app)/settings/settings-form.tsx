"use client";

import { Card } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { NativeSelect } from "@resana/ui/select";
import { SwitchField } from "@resana/ui/switch";
import { useTranslations } from "next-intl";
import { ActionForm, SubmitButton } from "@/components/action-form";
import type { components } from "@/lib/api/schema";
import { saveSettings } from "./actions";

type Settings = components["schemas"]["tik_api__api__v1__org__SettingsOut"];

/** The organisation's policies: who reads a report, how long referee answers stay, notices, billing, test mode. */
export function SettingsForm({ settings, packages }: { settings: Settings; packages: { id: string; name: string }[] }) {
  const t = useTranslations("settings");
  return (
    <Card className="p-5">
      <SectionTitle className="mb-4 text-lg font-semibold">{t("policies")}</SectionTitle>
      <ActionForm action={saveSettings} success={t("saved")} className="space-y-5">
        <input type="hidden" name="version" value={settings.version} />
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t("defaultPackage")}>
            <NativeSelect name="default_package_id" defaultValue={settings.default_package_id ?? ""}>
              <option value="">{t("none")}</option>
              {settings.default_package_id && !packages.some((p) => p.id === settings.default_package_id) ? (
                <option value={settings.default_package_id}>{t("currentUnavailable")}</option>
              ) : null}
              {packages.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </NativeSelect>
          </Field>
          <Field label={t("reportAccess")} hint={t("reportAccessHint")}>
            <NativeSelect name="report_access" defaultValue={settings.report_access}>
              <option value="requester_and_admins">{t("accessRequester")}</option>
              <option value="team">{t("accessTeam")}</option>
            </NativeSelect>
          </Field>
          <Field label={t("retention")} hint={t("retentionHint")}>
            <Input
              name="reference_retention_months"
              type="number"
              min={1}
              max={12}
              defaultValue={settings.reference_retention_months}
              ltr
            />
          </Field>
          <Field label={t("noticeDays")} hint={t("noticeDaysHint")}>
            <Input
              name="candidate_notice_days"
              type="number"
              min={5}
              max={30}
              defaultValue={settings.candidate_notice_days}
              ltr
            />
          </Field>
          <Field label={t("inviteExpiry")}>
            <Input
              name="invite_expiry_days"
              type="number"
              min={1}
              max={7}
              defaultValue={settings.invite_expiry_days}
              ltr
            />
          </Field>
          <Field label={t("billingMode")} hint={t("billingHint")}>
            <NativeSelect name="billing_mode" defaultValue={settings.billing_mode}>
              <option value="prepaid">{t("prepaid")}</option>
              <option value="invoice">{t("invoice")}</option>
            </NativeSelect>
          </Field>
        </div>
        <fieldset className="space-y-2">
          <legend className="mb-1 text-sm font-medium">{t("channels")}</legend>
          {(["sms", "email", "telegram", "bale"] as const).map((c) => (
            <CheckboxField
              key={c}
              name="invite_channels"
              value={c}
              label={t(`channel.${c}`)}
              defaultChecked={settings.invite_channels.includes(c)}
            />
          ))}
        </fieldset>
        <SwitchField
          name="require_manager_reference"
          label={t("requireManager")}
          defaultChecked={settings.require_manager_reference}
        />
        <SwitchField
          name="test_mode"
          label={t("testMode")}
          description={t("testModeHint")}
          defaultChecked={settings.test_mode}
        />
        <SubmitButton>{t("save")}</SubmitButton>
      </ActionForm>
    </Card>
  );
}
