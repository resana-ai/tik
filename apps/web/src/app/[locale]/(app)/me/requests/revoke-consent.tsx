"use client";

import { Undo2 } from "lucide-react";
import { Button } from "@resana/ui/button";
import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { StepUp } from "@/components/step-up";
import { revokeConsent } from "../actions";

/** Withdrawing needs a fresh code too: it stops running checks and cuts the employer's access at once. */
export function RevokeConsent({ id }: { id: string }) {
  const t = useTranslations("me");
  const [open, setOpen] = useState(false);
  const [pending, start] = useTransition();
  if (!open) {
    return (
      <Button size="sm" variant="outline" onClick={() => setOpen(true)}>
        <Undo2 aria-hidden /> {t("revoke")}
      </Button>
    );
  }
  return (
    <div className="w-full space-y-2">
      <p className="text-sm text-muted">{t("revokeBody")}</p>
      <StepUp
        payload={{ purpose: "consent_revoke", consent_id: id }}
        disabled={pending}
        label={t("revokeSend")}
        onToken={(token) =>
          start(async () => {
            const result = await revokeConsent(id, token);
            if (result.ok) window.location.reload();
            else toast({ title: result.error.title, tone: "danger" });
          })
        }
      />
    </div>
  );
}
