import { getTranslations, setRequestLocale } from "next-intl/server";
import { ReportView } from "@/components/report-view";
import { call } from "@/lib/api/raw";
import { getMe } from "@/lib/session";
import { unwrap } from "@/lib/api/server";
import { accessStamp } from "@/lib/request-access";
import type { Report } from "@/lib/types";
import { PrintButton } from "./print-button";

type Props = { params: Promise<{ locale: string; id: string }> };

export async function generateMetadata({ params }: Props) {
  const { locale } = await params;
  const t = await getTranslations({ locale, namespace: "report" });
  return { title: t("title") };
}

/** A print-ready view of the report: the same content, no navigation (spec §6, report PDF). */
export default async function PrintPage({ params }: Props) {
  const { locale, id } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("report");
  if (!accessStamp(await getMe(), "reports")) return null;
  const report = unwrap(await call<Report>("GET", `/v1/verification-requests/${id}/report`));
  return (
    <main id="main" className="space-y-4">
      <div className="flex items-center justify-between print:hidden">
        <h1 className="text-xl font-bold">{t("title")}</h1>
        <PrintButton label={t("print")} />
      </div>
      <ReportView report={report} audience="employer" />
    </main>
  );
}
