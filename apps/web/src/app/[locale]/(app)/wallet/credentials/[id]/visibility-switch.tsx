"use client";

import { Switch } from "@resana/ui/switch";
import { toast } from "@resana/ui/toast";
import { useTranslations } from "next-intl";
import { useId, useState, useTransition } from "react";
import { setVisibility } from "../../actions";

/** Show or hide this credential's tick on the Resana profile; test data can never be shown there. */
export function VisibilitySwitch({ id, initial, sandbox }: { id: string; initial: boolean; sandbox: boolean }) {
  const t = useTranslations("credential");
  const [on, setOn] = useState(initial);
  const [pending, start] = useTransition();
  const label = useId();
  return (
    <div className="flex items-center justify-between gap-4">
      <div>
        <p id={label} className="text-sm font-medium">
          {t("visibility")}
        </p>
        <p className="text-xs text-muted">{sandbox ? t("visibilitySandbox") : t("visibilityHint")}</p>
      </div>
      <Switch
        aria-labelledby={label}
        checked={on}
        disabled={sandbox || pending}
        onCheckedChange={(next) =>
          start(async () => {
            const result = await setVisibility(id, next);
            if (result.ok) setOn(next);
            else toast({ title: result.error.title, tone: "danger" });
          })
        }
      />
    </div>
  );
}
