"use client";

import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { useTransition } from "react";
import { StepUp } from "@/components/step-up";
import { confirmShareAction } from "../../actions";

/** A share an agent prepared stays closed until the owner confirms it with a code bound to its contents. */
export function ConfirmShare({ id }: { id: string }) {
  const t = useTranslations("shares");
  const [pending, start] = useTransition();
  return (
    <StepUp
      payload={{ purpose: "share", share_id: id }}
      label={t("confirm")}
      disabled={pending}
      onToken={(token) =>
        start(async () => {
          const result = await confirmShareAction(id, token);
          if (result.ok) window.location.reload();
          else toast({ title: result.error.title, tone: "danger" });
        })
      }
    />
  );
}
