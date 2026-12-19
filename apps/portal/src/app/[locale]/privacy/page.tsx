import { setRequestLocale } from "next-intl/server";
import { PrivacyContent } from "@/components/privacy-content";

export default async function Privacy({ params }: { params: Promise<{ locale: string }> }) {
  const { locale } = await params;
  setRequestLocale(locale);
  return <PrivacyContent />;
}
