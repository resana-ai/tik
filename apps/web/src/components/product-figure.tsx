"use client";

import { IsoFigure, type IsoStep } from "@resana/ui/iso";
import { type Device, deviceScene } from "@resana/ui/iso/devices";
import { renderScene, VIEW } from "@resana/ui/iso/engine";
import { ArrowLeft, ClipboardList, IdCard, Inbox, Package, Share2, ShieldCheck, Wallet } from "lucide-react";
import { useLocale } from "next-intl";
import { useMemo } from "react";
import { Link } from "@/i18n/navigation";

type Text = readonly [en: string, fa: string];
interface Place {
  icon: IsoStep["icon"];
  device: Device;
  label: Text;
  description: Text;
}

/** The pages a picture can lead to, each drawn as its own device. */
export const destinations = {
  "/packages": {
    icon: Package,
    device: "journal",
    label: ["Check packages", "بسته‌های بررسی"],
    description: ["Open Check packages", "رفتن به بسته‌های بررسی"],
  },
  "/requests/new": {
    icon: IdCard,
    device: "identity",
    label: ["New request", "درخواست جدید"],
    description: ["Send a verification request.", "برای متقاضی درخواست بررسی بفرستید."],
  },
  "/requests": {
    icon: Inbox,
    device: "inbox",
    label: ["Requests", "درخواست‌ها"],
    description: ["Open Requests", "رفتن به درخواست‌ها"],
  },
  "/wallet": {
    icon: Wallet,
    device: "certificate",
    label: ["Credential wallet", "کیف مدارک"],
    description: ["Keep verified credentials in one place.", "مدارک تأییدشده را یک‌جا نگه دارید."],
  },
  "/wallet/shares": {
    icon: Share2,
    device: "relay",
    label: ["Shared credentials", "مدارک اشتراکی"],
    description: ["Open Shared credentials", "رفتن به مدارک اشتراکی"],
  },
  "/me/requests": {
    icon: ClipboardList,
    device: "archive",
    label: ["My requests", "درخواست‌های من"],
    description: ["Open My requests", "رفتن به درخواست‌های من"],
  },
  "/verify": {
    icon: ShieldCheck,
    device: "scanner",
    label: ["Verify a file", "بررسی مدرک"],
    description: ["Check a credential by its code.", "اعتبار مدرک را با کد آن بررسی کنید."],
  },
} as const satisfies Record<string, Place>;
export type Destination = keyof typeof destinations;

const HOME: readonly Destination[] = ["/requests/new", "/wallet", "/verify"];
const PANEL: readonly Destination[] = ["/requests/new", "/verify"];
const placed = (places: readonly Destination[]) =>
  deviceScene(places.map((id) => ({ id, device: destinations[id].device })));

/** The pages of this section as a scene. Its pieces answer to the pointer; its buttons lead to the pages they show. */
export function ProductFigure({
  panel = false,
  links = panel ? PANEL : HOME,
}: {
  panel?: boolean;
  links?: readonly Destination[];
}) {
  const fa = useLocale() === "fa";
  const pick = (text: Text) => text[fa ? 1 : 0];
  const key = links.join();
  // eslint-disable-next-line react-hooks/exhaustive-deps -- the pages, not the array around them, make the scene
  const scene = useMemo(() => placed(links), [key]);
  return (
    <IsoFigure
      scene={scene}
      size={panel ? "panel" : "hero"}
      label={fa ? "تصویر تعاملی" : "Interactive picture"}
      steps={links.map((href) => ({
        id: href,
        href,
        icon: destinations[href].icon,
        label: pick(destinations[href].label),
        description: pick(destinations[href].description),
      }))}
      renderLink={(step) => (
        <Link className="product-step" href={step.href as Destination}>
          <step.icon aria-hidden className="size-4" />
          {step.label}
          <ArrowLeft aria-hidden className="size-4 ltr:rotate-180" />
        </Link>
      )}
    />
  );
}

const still = renderScene(placed(HOME));

/** The same scene as a still picture. */
export function ProductScene({ className = "" }: { className?: string }) {
  return (
    <svg
      aria-hidden
      className={`iso-scene ${className}`}
      viewBox={`0 0 ${VIEW[0]} ${VIEW[1]}`}
      dangerouslySetInnerHTML={{ __html: still }}
    />
  );
}
