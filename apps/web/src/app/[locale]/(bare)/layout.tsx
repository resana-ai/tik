import { redirect } from "next/navigation";
import { setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { hasSession } from "@/lib/session";

async function Gate({ children }: { children: ReactNode }) {
  if (!(await hasSession())) redirect("/api/auth/refresh");
  return <>{children}</>;
}

/** Pages without the shell (a print view): still behind the sign-in. */
export default async function BareLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  return (
    <div className="mx-auto max-w-3xl px-4 py-8 print:max-w-none print:p-0">
      <Suspense fallback={<p role="status">…</p>}>
        <Gate>{children}</Gate>
      </Suspense>
    </div>
  );
}
