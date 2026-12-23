import { ProductFigure } from "@/components/product-figure";
import { PageHeader } from "@resana/ui/page-header";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { VerifyForm } from "./verify-form";

type Props = { params: Promise<{ locale: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "verifyPage" });
  return { title: t("title") };
}

export default async function VerifyPage({ params }: Props) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("verifyPage");
  return (
    <div className="space-y-4">
      <div className="workspace-intro section-intro">
        <PageHeader title={t("title")} description={t("body")} />
        <ProductFigure panel links={["/wallet", "/wallet/shares"]} />
      </div>
      <VerifyForm />
    </div>
  );
}
