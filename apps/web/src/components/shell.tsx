"use client";

import { CopilotTasks } from "./copilot-tasks";

import { FeatureMenu } from "@/components/feature-menu";
import type { copilotContext } from "@/lib/copilot";
import { assistantHeader } from "@/lib/assistant-header";
import { AppShell, type NavSection } from "@resana/ui/app-shell";
import { Avatar } from "@resana/ui/avatar";
import { initials } from "@resana/ui/format";
import { Button } from "@resana/ui/button";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@resana/ui/dropdown-menu";
import { LocaleSwitcher } from "@resana/ui/locale-switcher";
import { ThemeToggle } from "@resana/ui/theme";
import {
  BadgeCheck,
  ClipboardCheck,
  Inbox,
  LogOut,
  Package,
  Settings,
  ShieldCheck,
  Share2,
  Wallet,
  Wrench,
  AlertOctagon,
  Server,
} from "lucide-react";
import { useLocale, useTranslations } from "next-intl";
import type { ComponentProps, ReactNode } from "react";
import { CommandField, CommandPalette } from "@/components/command-palette";
import { Link, usePathname, useRouter } from "@/i18n/navigation";

function ShellLink({ href, ...props }: Omit<ComponentProps<typeof Link>, "href"> & { href: string }) {
  return <Link href={href as ComponentProps<typeof Link>["href"]} {...props} />;
}

export interface ShellAccess {
  /** The person may order checks for an organisation. */
  employer: boolean;
  /** Request readers can follow the records they were assigned. */
  readRequests?: boolean;
  /** The person manages the organisation (packages, settings, webhooks). */
  admin: boolean;
  /** Tik staff: the manual queue, disputes and providers. */
  staff: boolean;
}

/** The employer panel and the person's wallet share one shell; sections appear by what the person may do. */
export function Shell({
  brand,
  userName,
  access,
  copilot = null,
  children,
}: {
  brand: ReactNode;
  userName: string;
  access: ShellAccess;
  /** Core's copilot on the Resana Hire Stack; the command menu then also asks Resana assistant. */
  copilot?: ReturnType<typeof copilotContext>;
  children: ReactNode;
}) {
  const t = useTranslations("shell");
  const locale = useLocale();
  const pathname = usePathname();
  const router = useRouter();
  const nav: NavSection[] = [];
  if (access.employer || access.readRequests) {
    nav.push({
      title: t("employer"),
      items: [
        { href: "/requests", label: t("requests"), icon: <ClipboardCheck /> },
        ...(access.employer ? [{ href: "/packages", label: t("packages"), icon: <Package /> }] : []),
        ...(access.admin ? [{ href: "/settings", label: t("settings"), icon: <Settings /> }] : []),
      ],
    });
  }
  nav.push({
    title: t("personal"),
    items: [
      { href: "/wallet", label: t("wallet"), icon: <Wallet />, exact: true },
      { href: "/wallet/shares", label: t("shares"), icon: <Share2 /> },
      { href: "/wallet/verify/identity", label: t("verifyMe"), icon: <BadgeCheck /> },
      { href: "/me/requests", label: t("myRequests"), icon: <Inbox /> },
    ],
  });
  if (access.staff) {
    nav.push({
      title: t("console"),
      items: [
        { href: "/console/ops", label: t("ops"), icon: <Wrench /> },
        { href: "/console/disputes", label: t("disputes"), icon: <AlertOctagon /> },
        { href: "/console/providers", label: t("providers"), icon: <Server /> },
      ],
    });
  }
  nav.push({ items: [{ href: "/verify", label: t("verifyPage"), icon: <ShieldCheck /> }] });
  const pages = nav.flatMap((section) => section.items.map((item) => ({ href: item.href, label: item.label })));
  return (
    <>
      <AppShell
        brand={brand}
        nav={nav}
        pathname={pathname}
        linkComponent={ShellLink}
        navLabel={t("navigation")}
        topbarStart={<CommandField locale={locale} copilot={Boolean(copilot)} product="tik" pathname={pathname} />}
        copilot={assistantHeader(copilot, locale)}
        banner={<CopilotTasks locale={locale} context={copilot} />}
        topbarEnd={
          <>
            <CommandField locale={locale} copilot={Boolean(copilot)} compact />
            <FeatureMenu canRequest={access.employer} />
            <LocaleSwitcher
              options={[
                { locale: "fa", href: pathname === "/" ? "/" : pathname },
                { locale: "en", href: `/en${pathname === "/" ? "" : pathname}` },
              ]}
            />
            <ThemeToggle />
            <DropdownMenu>
              <DropdownMenuTrigger asChild>
                <Button variant="ghost" size="icon" aria-label={`${t("account")} · ${initials(userName)}`}>
                  <Avatar name={userName} size="sm" />
                </Button>
              </DropdownMenuTrigger>
              <DropdownMenuContent>
                <DropdownMenuLabel>{userName}</DropdownMenuLabel>
                <DropdownMenuSeparator />
                <form action="/api/auth/logout" method="post">
                  <DropdownMenuItem asChild>
                    <button type="submit" className="w-full">
                      <LogOut /> {t("signOut")}
                    </button>
                  </DropdownMenuItem>
                </form>
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        }
      >
        {children}
      </AppShell>
      <CommandPalette
        url={copilot?.url ?? null}
        org={copilot?.org ?? null}
        product="tik"
        pathname={pathname}
        locale={locale}
        links={pages}
        onNavigate={(href) => router.push(href as Parameters<typeof router.push>[0])}
      />
    </>
  );
}
