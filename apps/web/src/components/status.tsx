import { Badge, type BadgeTone } from "@resana/ui/badge";
import { FlaskConical } from "lucide-react";
import { useTranslations } from "next-intl";

// Positive states use the product tone; waiting is a warning; nothing negative about a person is red:
// "unable to verify" and "not verified" are neutral on purpose (fairness, spec §10).
const TONES: Record<string, BadgeTone> = {
  // requests
  awaiting_consent: "warning",
  in_progress: "info",
  report_ready: "product",
  delivered: "product",
  expired: "neutral",
  cancelled: "neutral",
  // checks
  pending_consent: "warning",
  consented: "info",
  awaiting_input: "warning",
  queued: "info",
  awaiting_provider: "warning",
  manual_review: "warning",
  completed: "product",
  disputed: "warning",
  declined: "neutral",
  fulfilled_by_credential: "product",
  // results
  verified: "product",
  discrepancy: "warning",
  not_verified: "neutral",
  unable_to_verify: "neutral",
  // credentials and shares
  active: "product",
  suspended: "warning",
  revoked: "neutral",
  pending_confirmation: "warning",
  // references
  invited: "info",
  opened: "info",
  submitted: "product",
  flagged: "warning",
  excluded: "neutral",
  bounced: "warning",
  // notices, disputes, ops
  sent: "info",
  responded: "product",
  lapsed: "neutral",
  open: "warning",
  under_review: "info",
  upheld: "product",
  rejected: "neutral",
  withdrawn: "neutral",
  awaiting_second_approval: "warning",
  done: "product",
  // providers
  healthy: "product",
  degraded: "warning",
  down: "danger",
  disabled: "neutral",
  accepted: "product",
};

/** A status as a colored badge with its Persian/English label (unknown values shown as is). */
export function Status({ value }: { value: string }) {
  const t = useTranslations("status");
  return (
    <Badge tone={TONES[value] ?? "neutral"} dot>
      {t.has(value) ? t(value) : value}
    </Badge>
  );
}

/** The level of evidence behind a result, in words and never in colour alone. */
export function Assurance({ value }: { value: string | null | undefined }) {
  const t = useTranslations("assurance");
  if (!value) return null;
  return <Badge tone={value === "source_verified" ? "product" : "neutral"}>{t.has(value) ? t(value) : value}</Badge>;
}

/** Test data is never shown as if it were a real registry result (spec §10). */
export function SandboxBadge({ environment }: { environment: string | null | undefined }) {
  const t = useTranslations("common");
  if (environment !== "sandbox") return null;
  return (
    <Badge tone="warning">
      <FlaskConical aria-hidden /> {t("sandbox")}
    </Badge>
  );
}
