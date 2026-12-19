import { Alert } from "@resana/ui/alert";
import { Card } from "@resana/ui/card";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { env } from "@/lib/env";

export default async function Home({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string }>;
  searchParams: Promise<{ auth?: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("home");
  const { auth } = await searchParams;
  return (
    <>
      {auth === "failed" ? (
        <Alert tone="danger" title={t("authFailed")}>
          <a
            className="flex min-h-11 w-fit items-center font-semibold underline underline-offset-4"
            href={locale === "fa" ? "/api/auth/login?retry=fa" : "/api/auth/login?retry=en"}
            referrerPolicy="no-referrer"
          >
            {locale === "fa" ? "تلاش دوباره برای ورود" : "Retry sign-in"}
          </a>
        </Alert>
      ) : null}
      <Card className="space-y-3 p-5">
        <h1 className="text-xl font-bold">{t("title")}</h1>
        <p>{t("body")}</p>
        <p className="text-sm text-muted">{t("hint")}</p>
      </Card>
      <Card className="space-y-2 p-5">
        <h2 className="font-bold">{t("promiseTitle")}</h2>
        <ul className="list-disc space-y-1 ps-5 text-sm">
          <li>{t("promise1")}</li>
          <li>{t("promise2")}</li>
          <li>{t("promise3")}</li>
          <li>{t("promise4")}</li>
        </ul>
        <p className="text-sm text-muted">
          {t("walletNote")}{" "}
          <a className="underline" href={env().WEB_URL} referrerPolicy="no-referrer" rel="noreferrer">
            {env().WEB_URL.replace(/^https?:\/\//, "")}
          </a>
        </p>
      </Card>
    </>
  );
}
