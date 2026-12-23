"use server";

import type { ActionResult } from "@/lib/action-result";
import { call } from "@/lib/api/raw";
import { idempotency, settle } from "@/lib/actions";
import { int, list, pathId, text } from "@/lib/form";

const TYPES = ["identity", "degree", "employment", "certificate", "reference"];

export async function createPackage(form: FormData): Promise<ActionResult> {
  const checks = list(form, "checks")
    .filter((c) => TYPES.includes(c))
    .map((type) => ({
      type,
      count: 1,
      ...(type === "reference"
        ? { min_referees: int(form, "min_referees") ?? 3, require_manager: form.get("require_manager") === "on" }
        : {}),
    }));
  return settle(
    await call("POST", "/v1/org/packages", {
      headers: idempotency(form),
      body: { name_fa: text(form, "name_fa") ?? "", name_en: text(form, "name_en") ?? "", checks },
    }),
  );
}

export async function archivePackage(form: FormData): Promise<ActionResult> {
  return settle(await call("DELETE", `/v1/org/packages/${pathId(form, "id")}`));
}
