"use client";

import { useEffect, useState, type ReactNode } from "react";

/** The API enforces access on every read. Remove an already rendered disclosure at expiry too. */
export function ShareExpiry({
  expiresAt,
  children,
  unavailable,
}: {
  expiresAt: string;
  children: ReactNode;
  unavailable: ReactNode;
}) {
  const [expired, setExpired] = useState(false);
  useEffect(() => {
    const end = Date.parse(expiresAt);
    let timeout: ReturnType<typeof setTimeout>;
    function refresh() {
      clearTimeout(timeout);
      const remaining = end - Date.now();
      if (!Number.isFinite(remaining) || remaining <= 0) {
        setExpired(true);
        return;
      }
      // Long-lived shares can exceed the browser's signed 32-bit timer limit.
      timeout = setTimeout(refresh, Math.min(remaining, 2_147_483_647));
    }
    timeout = setTimeout(refresh, 0);
    document.addEventListener("visibilitychange", refresh);
    window.addEventListener("pageshow", refresh);
    return () => {
      clearTimeout(timeout);
      document.removeEventListener("visibilitychange", refresh);
      window.removeEventListener("pageshow", refresh);
    };
  }, [expiresAt]);
  return expired ? unavailable : children;
}
