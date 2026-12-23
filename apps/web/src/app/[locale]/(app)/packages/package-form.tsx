"use client";

import { Card } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { useTranslations } from "next-intl";
import { ActionForm, SubmitButton, useFieldError } from "@/components/action-form";
import { createPackage } from "./actions";

const CHECKS = ["identity", "degree", "employment", "certificate", "reference"] as const;

function Fields() {
  const t = useTranslations("packages");
  const k = useTranslations("kinds");
  const error = useFieldError("checks");
  const nameFaError = useFieldError("name_fa");
  const nameEnError = useFieldError("name_en");
  return (
    <div className="space-y-4">
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label={t("nameFa")} error={nameFaError} required>
          <Input name="name_fa" dir="rtl" required minLength={2} maxLength={120} />
        </Field>
        <Field label={t("nameEn")} error={nameEnError} required>
          <Input name="name_en" ltr required minLength={2} maxLength={120} />
        </Field>
      </div>
      <fieldset className="space-y-2">
        <legend className="mb-1 text-sm font-medium">{t("checks")}</legend>
        {CHECKS.map((type) => (
          <CheckboxField key={type} name="checks" value={type} label={k(type)} />
        ))}
        {error ? (
          <p role="alert" className="text-sm text-danger-fg">
            {error}
          </p>
        ) : null}
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-[10rem_1fr]">
        <Field label={t("minReferees")} hint={t("minRefereesHint")}>
          <Input name="min_referees" type="number" min={2} max={5} defaultValue={3} ltr />
        </Field>
        <CheckboxField name="require_manager" label={t("requireManager")} defaultChecked />
      </div>
      <SubmitButton>{t("create")}</SubmitButton>
    </div>
  );
}

export function PackageForm() {
  const t = useTranslations("packages");
  return (
    <Card className="mt-8 p-5">
      <SectionTitle className="mb-1 text-lg font-semibold">{t("newTitle")}</SectionTitle>
      <p className="mb-4 text-sm text-muted">{t("newBody")}</p>
      <ActionForm action={createPackage} success={t("created")} reset>
        <Fields />
      </ActionForm>
    </Card>
  );
}
