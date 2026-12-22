import { LoadingScreen } from "@resana/ui/loading";
import { redirect } from "next/navigation";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { type ReactNode, Suspense } from "react";
import { Brand } from "@/components/brand";
import { CompanyTheme } from "@/components/company-theme";
import { Shell } from "@/components/shell";
import { copilotContext } from "@/lib/copilot";
import { getMe } from "@/lib/session";

async function SignedIn({ children }: { children: ReactNode }) {
  const me = await getMe();
  if (!me) redirect("/api/auth/refresh");
  const org = me.orgs.find((o) => o.id === me.org_id);
  return (
    <>
      <CompanyTheme orgId={me.org_id} />
      <Shell
        brand={<Brand org={org?.name} />}
        userName={me.name}
        access={{
          employer: me.can_request && Boolean(me.org_id),
          readRequests: Boolean(
            me.org_id && me.relations?.some((role) => role === "hiring_manager" || role === "viewer"),
          ),
          admin: me.can_manage_org,
          staff: me.is_staff,
        }}
        copilot={me.can_request ? copilotContext(me.org_id, me.orgs) : null}
      >
        {children}
      </Shell>
    </>
  );
}

export default async function AppLayout({
  children,
  params,
}: {
  children: ReactNode;
  params: Promise<{ locale: string }>;
}) {
  const { locale } = await params;
  setRequestLocale(locale);
  const t = await getTranslations("common");
  return (
    <Suspense fallback={<LoadingScreen label={t("loading")} />}>
      <SignedIn>{children}</SignedIn>
    </Suspense>
  );
}
