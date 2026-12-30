"use client";

import { Alert } from "@resana/ui/alert";
import { Card } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { Input } from "@resana/ui/input";
import { SectionTitle } from "@resana/ui/section-title";
import { NativeSelect } from "@resana/ui/select";
import { useLocale, useTranslations } from "next-intl";
import { useState } from "react";
import { ActionForm, SubmitButton, useFieldError } from "@/components/action-form";
import { createRequest } from "../actions";

interface Option {
  id: string;
  name: string;
  checks: string[];
  price: string;
  slaDays: number;
}

const CHECKS = ["identity", "degree", "employment", "certificate", "reference"] as const;

function Fields({
  packages,
  preselected,
  active = [...CHECKS],
}: {
  packages: Option[];
  preselected?: string;
  active?: string[];
}) {
  const t = useTranslations("newRequest");
  const k = useTranslations("kinds");
  const locale = useLocale();
  const [mode, setMode] = useState<"package" | "custom">(
    packages.length === 0 || preselected === "custom" ? "custom" : "package",
  );
  const [chosen, setChosen] = useState(
    preselected && packages.some((p) => p.id === preselected) ? preselected : (packages[0]?.id ?? ""),
  );
  const [picked, setPicked] = useState<string[]>(active.includes("identity") ? ["identity"] : []);
  const nameError = useFieldError("name");
  const mobileError = useFieldError("mobile");
  const emailError = useFieldError("email");
  const contactError = useFieldError("candidate");
  return (
    <div className="grid gap-6 lg:grid-cols-[minmax(0,2fr)_minmax(0,1fr)]">
      <input type="hidden" name="return_locale" value={locale} />
      <div className="space-y-6">
        <Card className="space-y-4 p-5">
          <SectionTitle className="text-lg font-semibold">{t("candidateTitle")}</SectionTitle>
          <Field label={t("name")} required error={nameError}>
            <Input name="name" maxLength={200} autoComplete="off" required />
          </Field>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t("mobile")} hint={t("contactHint")} error={mobileError ?? contactError}>
              <Input name="mobile" ltr type="tel" maxLength={32} autoComplete="off" />
            </Field>
            <Field label={t("email")} error={emailError}>
              <Input name="email" ltr type="email" maxLength={200} autoComplete="off" />
            </Field>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t("roleTitle")} optional>
              <Input name="role_title" maxLength={160} />
            </Field>
            <Field label={t("externalRef")} hint={t("externalRefHint")} optional>
              <Input name="external_ref" maxLength={120} ltr />
            </Field>
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label={t("purpose")}>
              <NativeSelect name="purpose" defaultValue="pre_employment">
                <option value="pre_employment">{t("purposes.pre_employment")}</option>
                <option value="contractor_engagement">{t("purposes.contractor_engagement")}</option>
                <option value="onboarding">{t("purposes.onboarding")}</option>
              </NativeSelect>
            </Field>
            <Field label={t("inviteLanguage")}>
              <NativeSelect name="locale" defaultValue={locale}>
                <option value="fa">{locale === "en" ? "Persian" : "فارسی"}</option>
                <option value="en">English</option>
              </NativeSelect>
            </Field>
          </div>
        </Card>
        <Card className="space-y-4 p-5">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <SectionTitle className="text-lg font-semibold">{t("checksTitle")}</SectionTitle>
            <div role="group" aria-label={t("checksTitle")} className="flex flex-wrap gap-2 text-sm">
              <button
                type="button"
                disabled={packages.length === 0}
                aria-pressed={mode === "package"}
                onClick={() => setMode("package")}
                className="min-h-11 rounded-control disabled:opacity-50 border border-line px-3 py-1.5 aria-pressed:border-product-strong aria-pressed:bg-product-soft"
              >
                {t("fromPackage")}
              </button>
              <button
                type="button"
                aria-pressed={mode === "custom"}
                onClick={() => setMode("custom")}
                className="min-h-11 rounded-control border border-line px-3 py-1.5 aria-pressed:border-product-strong aria-pressed:bg-product-soft"
              >
                {t("custom")}
              </button>
            </div>
          </div>
          {mode === "package" ? (
            <fieldset className="grid gap-3 sm:grid-cols-2">
              <legend className="sr-only">{t("fromPackage")}</legend>
              {packages.map((p) => (
                <label
                  key={p.id}
                  className="flex min-w-0 cursor-pointer flex-col [overflow-wrap:anywhere] gap-1 rounded-card border border-line p-4 has-[:checked]:border-product-strong has-[:checked]:bg-product-soft"
                >
                  <span className="flex items-center gap-2">
                    <input
                      type="radio"
                      name="package_id"
                      aria-labelledby={`package-${p.id}-label`}
                      aria-describedby={`package-${p.id}-checks package-${p.id}-terms`}
                      value={p.id}
                      checked={chosen === p.id}
                      onChange={() => setChosen(p.id)}
                    />
                    <span id={`package-${p.id}-label`} className="font-medium">
                      {p.name}
                    </span>
                  </span>
                  <span id={`package-${p.id}-checks`} className="text-xs text-muted">
                    {p.checks.map((c) => k(c)).join(locale === "fa" ? "، " : ", ")}
                  </span>
                  <span id={`package-${p.id}-terms`} className="text-sm">
                    {p.price} · {t("sla", { days: p.slaDays })}
                  </span>
                </label>
              ))}
            </fieldset>
          ) : (
            <fieldset className="space-y-2">
              <legend className="sr-only">{t("custom")}</legend>
              {CHECKS.filter((type) => active.includes(type)).map((type) => (
                <CheckboxField
                  key={type}
                  name="checks"
                  value={type}
                  label={k(type)}
                  checked={picked.includes(type)}
                  onCheckedChange={(on) =>
                    setPicked((current) => (on === true ? [...current, type] : current.filter((c) => c !== type)))
                  }
                />
              ))}
              {picked.includes("reference") ? (
                <CheckboxField name="require_manager" label={t("requireManager")} defaultChecked />
              ) : null}
              <p role="status" className="text-sm text-muted">
                {picked.length
                  ? t("customHint")
                  : locale === "en"
                    ? "Select at least one check to continue."
                    : "برای ادامه دست‌کم یک بررسی انتخاب کنید."}
              </p>
            </fieldset>
          )}
        </Card>
      </div>
      <aside className="space-y-4">
        <Alert tone="info" title={t("consentTitle")}>
          {t("consentBody")}
        </Alert>
        <Alert tone="ai" title={t("fairnessTitle")}>
          {t("fairnessBody")}
        </Alert>
        <SubmitButton
          size="lg"
          className="w-full"
          disabled={mode === "custom" ? picked.length === 0 : !packages.some((p) => p.id === chosen)}
        >
          {t("submit")}
        </SubmitButton>
      </aside>
    </div>
  );
}

export function NewRequestForm({
  packages,
  preselected,
  active = [...CHECKS],
}: {
  packages: Option[];
  preselected?: string;
  active?: string[];
}) {
  return (
    <ActionForm action={createRequest}>
      <Fields active={active} packages={packages} preselected={preselected} />
    </ActionForm>
  );
}
