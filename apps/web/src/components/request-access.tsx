import { getLocale } from "next-intl/server";
import { Suspense, type ReactNode } from "react";
import { accessStamp, type Area } from "@/lib/request-access";
import { getMe } from "@/lib/session";
import { AccessNotice, RequestAccessWatch } from "./request-access-watch";

async function Checked({ area, children }: { area: Area; children: ReactNode }) {
  const [locale, me] = await Promise.all([getLocale(), getMe()]);
  const stamp = accessStamp(me, area);
  return stamp ? (
    <RequestAccessWatch key={stamp} area={area} expected={stamp} fa={locale === "fa"}>
      {children}
    </RequestAccessWatch>
  ) : (
    <AccessNotice fa={locale === "fa"} />
  );
}

export function RequestAccess({ area, children }: { area: Area; children: ReactNode }) {
  return (
    <Suspense fallback={<p role="status">…</p>}>
      <Checked area={area}>{children}</Checked>
    </Suspense>
  );
}
