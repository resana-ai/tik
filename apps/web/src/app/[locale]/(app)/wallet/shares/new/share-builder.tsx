"use client";

import { Alert } from "@resana/ui/alert";
import { Card } from "@resana/ui/card";
import { CheckboxField } from "@resana/ui/checkbox";
import { Field } from "@resana/ui/field";
import { NativeSelect } from "@resana/ui/select";
import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { useMemo, useState, useTransition } from "react";
import { StepUp } from "@/components/step-up";
import { createShare } from "../../actions";

interface Cred {
  id: string;
  title: string;
  type: string;
  fields: string[];
  sandbox: boolean;
}

/** Choose what to show, to whom and for how long; a code bound to exactly that choice confirms it. */
export function ShareBuilder({
  credentials,
  preselected,
  defaultDays,
  orgs,
}: {
  credentials: Cred[];
  preselected?: string;
  defaultDays: number;
  orgs: { id: string; name: string }[];
}) {
  const t = useTranslations("shareNew");
  const f = useTranslations("credential.fields");
  const [chosen, setChosen] = useState<Record<string, string[]>>(() =>
    preselected && credentials.some((c) => c.id === preselected) ? { [preselected]: [] } : {},
  );
  const [audience, setAudience] = useState<"link" | "org">("link");
  const [orgId, setOrgId] = useState(orgs[0]?.id ?? "");
  const [days, setDays] = useState(defaultDays);
  const [pending, start] = useTransition();
  const [idem] = useState(() => crypto.randomUUID());

  const selected = Object.keys(chosen);
  const body = useMemo(
    () => ({
      credential_ids: selected,
      disclosed_fields: Object.fromEntries(selected.map((id) => [id, chosen[id] ?? []])),
      audience: audience === "org" ? { type: "org" as const, org_id: orgId } : { type: "link" as const },
      expires_in_days: days,
    }),
    [selected, chosen, audience, orgId, days],
  );
  const ready =
    selected.length > 0 &&
    selected.every((id) => (chosen[id]?.length ?? 0) > 0) &&
    (audience !== "org" || orgs.some((org) => org.id === orgId));
  const anySandbox = selected.some((id) => credentials.find((c) => c.id === id)?.sandbox);

  const toggleCredential = (id: string, on: boolean) =>
    setChosen((current) => {
      const next = { ...current };
      if (on) next[id] = [];
      else delete next[id];
      return next;
    });
  const toggleField = (id: string, field: string, on: boolean) =>
    setChosen((current) => ({
      ...current,
      [id]: on ? [...(current[id] ?? []), field] : (current[id] ?? []).filter((x) => x !== field),
    }));

  const submit = (token: string) =>
    start(async () => {
      const result = await createShare(body, token, idem);
      if (result && !result.ok)
        toast({ title: result.error.title, description: result.error.detail ?? undefined, tone: "danger" });
    });

  return (
    <div className="grid gap-6 lg:grid-cols-[2fr_1fr]">
      <div className="space-y-4">
        {credentials.length === 0 ? <Alert tone="info">{t("none")}</Alert> : null}
        {credentials.map((c) => (
          <Card key={c.id} className="space-y-3 p-5">
            <CheckboxField
              label={c.title}
              checked={c.id in chosen}
              onCheckedChange={(on) => toggleCredential(c.id, on === true)}
              description={c.sandbox ? t("sandbox") : undefined}
            />
            {c.id in chosen ? (
              <fieldset className="ms-7 grid gap-2 sm:grid-cols-2">
                <legend className="mb-1 text-xs text-muted">{t("fieldsHint")}</legend>
                {c.fields.map((field) => (
                  <CheckboxField
                    key={field}
                    label={f.has(field) ? f(field) : field}
                    checked={chosen[c.id]?.includes(field) ?? false}
                    onCheckedChange={(on) => toggleField(c.id, field, on === true)}
                  />
                ))}
              </fieldset>
            ) : null}
          </Card>
        ))}
      </div>
      <aside className="space-y-4">
        <Card className="space-y-4 p-5">
          <Field label={t("audience")}>
            <NativeSelect value={audience} onChange={(e) => setAudience(e.target.value as "link" | "org")}>
              <option value="link">{t("audienceLink")}</option>
              <option value="org">{t("audienceOrg")}</option>
            </NativeSelect>
          </Field>
          {audience === "org" ? (
            <Field label={t("organisation")}>
              <NativeSelect value={orgId} onChange={(e) => setOrgId(e.target.value)}>
                {orgs.map((o) => (
                  <option key={o.id} value={o.id}>
                    {o.name}
                  </option>
                ))}
              </NativeSelect>
            </Field>
          ) : null}
          <Field label={t("expiry")}>
            <NativeSelect value={String(days)} onChange={(e) => setDays(Number(e.target.value))}>
              {[7, 30, 90, 365].map((d) => (
                <option key={d} value={d}>
                  {t("days", { count: d })}
                </option>
              ))}
            </NativeSelect>
          </Field>
        </Card>
        {anySandbox ? <Alert tone="warning">{t("sandboxShare")}</Alert> : null}
        <Alert tone="info" title={t("codeTitle")}>
          {t("codeBody")}
        </Alert>
        <StepUp
          key={JSON.stringify(body)}
          payload={{ purpose: "share", share: body }}
          onToken={submit}
          label={t("send")}
          disabled={!ready || pending}
        />
        {!ready ? <p className="text-xs text-muted">{t("pickFields")}</p> : null}
      </aside>
    </div>
  );
}
