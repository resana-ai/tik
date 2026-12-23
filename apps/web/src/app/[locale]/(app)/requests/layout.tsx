import { setRequestLocale } from "next-intl/server";
import type { ReactNode } from "react";
import { RequestAccess } from "@/components/request-access";

export default async function AccessLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  setRequestLocale((await params).locale);
  return <RequestAccess area="requests">{children}</RequestAccess>;
}
