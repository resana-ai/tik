import { Alert } from "@resana/ui/alert";
import { getTranslations } from "next-intl/server";

/** A refusal in the person's words: the page gives the slug in `?error=` and this maps it to what to do next. */
export async function ProblemAlert({ code }: { code?: string }) {
  if (!code) return null;
  const t = await getTranslations("problems");
  const key = /^[a-z0-9-]{1,40}$/.test(code) && t.has(code) ? code : "generic";
  return (
    <Alert tone="danger" title={t(`${key}.title`)}>
      {t(`${key}.body`)}
    </Alert>
  );
}

export function codeParam(value: string | string[] | undefined): string | undefined {
  return typeof value === "string" ? value : undefined;
}
