import { PageHeader } from "@resana/ui/page-header";
import { getLocale, getTranslations, setRequestLocale } from "next-intl/server";
import { call } from "@/lib/api/raw";
import { unwrap } from "@/lib/api/server";
import { pick, type CredentialView } from "@/lib/types";
import { ShareBuilder } from "./share-builder";

type Props = { params: Promise<{ locale: string }>; searchParams: Promise<{ credential?: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "shareNew" });
  return { title: t("title") };
}

export default async function NewSharePage({ params, searchParams }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("shareNew");
  const k = await getTranslations("kinds");
  const lang = await getLocale();
  const { credential } = await searchParams;
  const items = unwrap(
    await call<{ items: CredentialView[] }>("GET", "/v1/me/credentials", { personal: true }),
  ).items.filter((c) => c.status === "active");
  const settings = unwrap(
    await call<{ default_share_expiry_days: number }>("GET", "/v1/me/settings", { personal: true }),
  );
  const me = unwrap(await call<{ orgs: { id: string; name: string }[] }>("GET", "/v1/me", { personal: true }));
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <ShareBuilder
        credentials={items.map((c) => ({
          id: c.id,
          title: pick(c.title, lang) || k(c.type as "identity"),
          type: c.type,
          fields: c.fields,
          sandbox: c.environment === "sandbox",
        }))}
        preselected={credential}
        defaultDays={settings.default_share_expiry_days}
        orgs={me.orgs}
      />
    </>
  );
}
