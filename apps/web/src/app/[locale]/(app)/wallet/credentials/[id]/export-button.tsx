"use client";

import { Button } from "@resana/ui/button";
import { toast } from "@resana/ui/toast";
import { Download } from "lucide-react";
import { useTranslations } from "next-intl";
import { useState, useTransition } from "react";
import { StepUp } from "@/components/step-up";
import { exportCredential } from "../../actions";

/** Download for an outside wallet: a fresh code bound to this credential, then the file. */
export function ExportButton({ id }: { id: string }) {
  const t = useTranslations("credential");
  const [open, setOpen] = useState(false);
  const [pending, start] = useTransition();
  const download = (token: string) =>
    start(async () => {
      const result = await exportCredential(id, token, "sd_jwt");
      if (!result.ok || !result.data) {
        toast({ title: result.ok ? t("exportFailed") : result.error.title, tone: "danger" });
        return;
      }
      const url = URL.createObjectURL(new Blob([result.data.body], { type: result.data.type }));
      const link = document.createElement("a");
      link.href = url;
      link.download = result.data.filename;
      link.click();
      URL.revokeObjectURL(url);
      setOpen(false);
    });
  if (!open) {
    return (
      <Button type="button" variant="outline" onClick={() => setOpen(true)}>
        <Download aria-hidden /> {t("export")}
      </Button>
    );
  }
  return (
    <div className="space-y-2">
      <p className="text-sm text-muted">{t("exportHint")}</p>
      <StepUp
        payload={{ purpose: "export", credential_id: id }}
        onToken={download}
        label={t("exportSend")}
        disabled={pending}
      />
    </div>
  );
}
