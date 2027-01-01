import { ArrowLeft } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Button } from "@resana/ui/button";
import { Input } from "@resana/ui/input";
import { getLocale, getTranslations } from "next-intl/server";
import type { ReactNode } from "react";
import { Field } from "@/components/field";
import { Submit } from "@/components/submit";
import { routing } from "@/i18n/routing";

/**
 * The second half of a one-time-code step. A plain form: a numeric field that the phone's keyboard and
 * SMS autofill know, a button, and where the code went. No script needed.
 */
export async function CodeForm({
  action,
  hidden,
  destination,
  label,
  cancelHref,
}: {
  action: (form: FormData) => Promise<void>;
  hidden: Record<string, string>;
  destination?: string;
  label: ReactNode;
  cancelHref?: string;
}) {
  const t = await getTranslations("code");
  const locale = await getLocale();
  // Keep a native return link so it works before hydration and without scripts.
  const backHref =
    cancelHref && locale !== routing.defaultLocale && /^\/[cer]\//.test(cancelHref)
      ? `/${locale}${cancelHref}`
      : cancelHref;
  return (
    <form action={action} className="space-y-4" aria-describedby="code-sent">
      {Object.entries(hidden).map(([name, value]) => (
        <input key={name} type="hidden" name={name} value={value} />
      ))}
      {destination ? (
        <Alert tone="info" id="code-sent">
          {t("sentTo")} <bdi dir="ltr">{destination}</bdi>
        </Alert>
      ) : null}
      <Field id="code" label={t("label")} hint={t("hint")}>
        <Input
          id="code"
          name="code"
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="[0-9۰-۹٠-٩]{4,10}"
          maxLength={10}
          required
          ltr
          className="text-center text-2xl tracking-[0.4em]"
        />
      </Field>
      <div className="flex flex-wrap gap-2">
        <Submit>{label}</Submit>
        {backHref ? (
          <Button asChild variant="ghost">
            <a href={backHref}>
              <ArrowLeft aria-hidden className="rtl:rotate-180" /> {t("back")}
            </a>
          </Button>
        ) : null}
      </div>
    </form>
  );
}
