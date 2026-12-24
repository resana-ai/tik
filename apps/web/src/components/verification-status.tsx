import { Alert } from "@resana/ui/alert";
import { connection } from "next/server";
import { cache } from "react";
import { env } from "@/lib/env";

export const verificationChecks = cache(async (): Promise<string[]> => {
  await connection();
  try {
    const result = await fetch(new URL("/verification-availability", env().API_INTERNAL_URL), {
      cache: "no-store",
      signal: AbortSignal.timeout(3000),
    });
    if (!result.ok) return [];
    const { checks } = (await result.json()) as { checks?: unknown };
    return Array.isArray(checks) ? checks.filter((item): item is string => typeof item === "string") : [];
  } catch {
    return [];
  }
});

export function VerificationUnavailable({ locale }: { locale: string }) {
  const fa = locale === "fa";
  return (
    <Alert tone="info" title={fa ? "فعلاً بررسی جدید ممکن نیست" : "New verification unavailable"}>
      {fa
        ? "الان منبعی برای این بررسی نداریم. مدرک‌های قبلی‌تان را می‌توانید ببینید، نشان بدهید یا اصالتشان را بررسی کنید."
        : "No active provider is available for this check. You can still view and share existing credentials in your wallet or verify a signed file."}
    </Alert>
  );
}
