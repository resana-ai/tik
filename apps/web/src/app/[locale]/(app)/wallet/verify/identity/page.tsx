import { verificationChecks, VerificationUnavailable } from "@/components/verification-status";
import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { IdentityWizard } from "./identity-wizard";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "verifyIdentity" });
  return { title: t("title") };
}

export default async function VerifyIdentityPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  if (!(await verificationChecks()).includes("identity")) return <VerificationUnavailable locale={locale} />;
  const t = await getTranslations("verifyIdentity");
  return (
    <>
      <PageHeader title={t("title")} description={t("description")} />
      <IdentityWizard lang={locale === "en" ? "en" : "fa"} />
    </>
  );
}
