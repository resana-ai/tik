"use client";

import { RefreshCw } from "lucide-react";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { useTranslations } from "next-intl";
import { useEffect, useState } from "react";
import { identityStatus, selfCheckStatus, type CheckState } from "./actions";

/** Retry a status read only. Never repeat the original request or its consent. */
export function CheckProgress({
  id,
  identity = false,
  message,
  onResult,
}: {
  id: string;
  identity?: boolean;
  message: string;
  onResult: (check: CheckState) => void;
}) {
  const t = useTranslations("errors");
  const [retry, setRetry] = useState(0);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    const read = async () => {
      const response = await (identity ? identityStatus(id) : selfCheckStatus(id)).catch(() => null);
      if (!active) return;
      if (!response?.ok || !response.data || response.data.id !== id) {
        setFailed(true);
        return;
      }
      const check = response.data;
      const fallback = identity && check.fallback_offered && check.result === "unable_to_verify";
      if (
        fallback ||
        ["completed", "disputed", "cancelled", "expired", "declined", "manual_review"].includes(check.status)
      ) {
        onResult(check);
      } else {
        timer = setTimeout(read, identity ? 1500 : 2000);
      }
    };
    void read();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [id, identity, onResult, retry]);

  return (
    <Card className="space-y-3 p-5" aria-live="polite">
      <p>{failed ? t("checkProgress") : message}</p>
      {failed ? (
        <Button
          type="button"
          variant="outline"
          onClick={() => {
            setFailed(false);
            setRetry((value) => value + 1);
          }}
        >
          <RefreshCw aria-hidden /> {t("retry")}
        </Button>
      ) : null}
    </Card>
  );
}
