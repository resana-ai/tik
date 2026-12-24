"use client";

import { LockKeyhole, RefreshCw, Wallet } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import type { Area } from "@/lib/request-access";

export function AccessNotice({ fa, unavailable = false }: { fa: boolean; unavailable?: boolean }) {
  const title = unavailable
    ? fa
      ? "بررسی دسترسی ممکن نیست"
      : "Access could not be verified"
    : fa
      ? "دسترسی شما تغییر کرده است"
      : "Your access has changed";
  const message = unavailable
    ? fa
      ? "تا زمان اتصال دوباره، اطلاعات این صفحه پنهان می‌ماند."
      : "This page stays hidden until we can verify your account again."
    : fa
      ? "برای دسترسی به درخواست‌ها، از مدیر سازمان کمک بگیرید. کیف مدارک شخصی شما همچنان در دسترس است."
      : "Ask the organisation administrator to review your permissions. You can still open your personal wallet.";
  const style = "inline-flex min-h-11 items-center gap-2 rounded-control border border-line px-4 text-sm font-medium";
  return (
    <section role="alert" className="mx-auto max-w-lg space-y-4 py-12">
      <LockKeyhole aria-hidden className="size-7" />
      <h1 className="text-2xl font-bold">{title}</h1>
      <p className="leading-7 text-muted">{message}</p>
      <div className="flex flex-wrap gap-3">
        {unavailable ? (
          <button className={style} type="button" onClick={() => window.location.reload()}>
            <RefreshCw aria-hidden className="size-4" /> {fa ? "بررسی دوباره" : "Check again"}
          </button>
        ) : null}
        <a className={style} href={fa ? "/wallet" : "/en/wallet"}>
          <Wallet aria-hidden className="size-4" /> {fa ? "کیف مدارک من" : "My wallet"}
        </a>
      </div>
    </section>
  );
}

type Status = "ready" | "checking" | "blocked" | "unavailable";

/** Server and API checks remain authoritative. This also retires data in already rendered tabs. */
export function RequestAccessWatch({
  children,
  area,
  expected,
  fa,
}: {
  children: ReactNode;
  area: Area;
  expected: string;
  fa: boolean;
}) {
  const [status, setStatus] = useState<Status>("ready");
  useEffect(() => {
    let stopped = false;
    let sequence = 0;
    const channel = typeof BroadcastChannel === "function" ? new BroadcastChannel("tik-access") : null;
    function close(next: "blocked" | "unavailable") {
      stopped = true;
      setStatus(next);
      // Other tabs must verify their own account and area. No identifiers are broadcast.
      if (next === "blocked") channel?.postMessage("check");
    }
    async function check(mask: boolean) {
      if (stopped) return;
      const mine = ++sequence;
      if (mask) setStatus("checking");
      if (document.visibilityState === "hidden") return;
      try {
        const result = await fetch("/api/request-access?area=" + area, {
          cache: "no-store",
          credentials: "same-origin",
          signal: AbortSignal.timeout(8000),
        });
        const payload = result.ok ? ((await result.json()) as { stamp?: string }) : null;
        if (stopped || mine !== sequence) return;
        if (result.status === 401 || result.status === 403 || (result.ok && payload?.stamp !== expected)) {
          close("blocked");
        } else if (!result.ok) {
          close("unavailable");
        } else {
          setStatus("ready");
        }
      } catch {
        if (!stopped && mine === sequence) close("unavailable");
      }
    }
    const recheck = () => {
      void check(true);
    };
    const restored = (event: PageTransitionEvent) => {
      if (event.persisted) recheck();
    };
    const hide = () => {
      if (!stopped) {
        sequence++;
        setStatus("checking");
      }
    };
    const onFocus = () => {
      void check(false);
    };
    const poll = window.setInterval(() => {
      if (!document.hidden) onFocus();
    }, 60_000);
    window.addEventListener("pagehide", hide);
    window.addEventListener("pageshow", restored);
    window.addEventListener("focus", onFocus);
    window.addEventListener("tik:permissions", recheck);
    document.addEventListener("visibilitychange", recheck);
    channel?.addEventListener("message", recheck);
    return () => {
      stopped = true;
      clearInterval(poll);
      channel?.close();
      window.removeEventListener("pagehide", hide);
      window.removeEventListener("pageshow", restored);
      window.removeEventListener("focus", onFocus);
      window.removeEventListener("tik:permissions", recheck);
      document.removeEventListener("visibilitychange", recheck);
    };
  }, [area, expected]);
  if (status === "blocked" || status === "unavailable")
    return <AccessNotice fa={fa} unavailable={status === "unavailable"} />;
  return (
    <>
      {status === "checking" ? <p role="status">{fa ? "بررسی دسترسی…" : "Checking access…"}</p> : null}
      <div style={{ display: status === "checking" ? "none" : "contents" }}>{children}</div>
    </>
  );
}
