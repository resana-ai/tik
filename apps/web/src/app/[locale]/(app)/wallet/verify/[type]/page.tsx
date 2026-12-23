import { verificationChecks, VerificationUnavailable } from "@/components/verification-status";
import { PageHeader } from "@resana/ui/page-header";
import { notFound } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { SelfCheckWizard } from "./self-check-wizard";

type Props = { params: Promise<{ locale: string; type: string }> };

const TYPES = ["degree", "employment", "certificate", "reference"] as const;

export async function generateMetadata({ params }: Props) {
  const { locale, type } = await params;
  const t = await getTranslations({ locale, namespace: "kinds" });
  return { title: (TYPES as readonly string[]).includes(type) ? t(type as "degree") : "" };
}

export default async function SelfCheckPage({ params }: Props) {
  const { locale, type } = await params;
  setRequestLocale(locale);
  if (!(TYPES as readonly string[]).includes(type)) notFound();
  if (!(await verificationChecks()).includes(type)) return <VerificationUnavailable locale={locale} />;
  const t = await getTranslations("selfCheck");
  const k = await getTranslations("kinds");
  return (
    <>
      <PageHeader title={k(type as "degree")} description={t(`intro.${type}` as "intro.degree")} />
      <SelfCheckWizard type={type as (typeof TYPES)[number]} lang={locale === "en" ? "en" : "fa"} />
    </>
  );
}
