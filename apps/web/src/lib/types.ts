/** Shapes of the API answers that its OpenAPI leaves open (reports, credentials, shares, ops). */

export type CheckType = "identity" | "degree" | "employment" | "certificate" | "reference";
export type ResultKind = "verified" | "discrepancy" | "not_verified" | "unable_to_verify";
export type Assurance = "self_declared" | "document_reviewed" | "source_verified";

export interface Bilingual {
  fa: string;
  en: string;
}

export interface ReportSection {
  type: CheckType;
  check_id: string;
  status: string;
  result?: ResultKind | null;
  method?: string | null;
  source?: string | null;
  environment?: string;
  assurance_level?: Assurance | null;
  explanation?: Bilingual | null;
  completed_at?: string | null;
  claimed?: Record<string, unknown>;
  verified?: Record<string, unknown>;
  note?: Bilingual | null;
  completed_count?: number;
  total_count?: number;
  referees?: RefereeView[];
  summary_id?: string;
  summary_status?: string;
}

export interface RefereeView {
  id: string;
  name: string;
  relationship: string;
  company?: string | null;
  status: string;
  flags: string[];
  answers?: { question_id: string; question: string; kind: string; answer: unknown }[];
}

export interface SummaryPoint {
  text: string;
  citations?: { referee_id?: string; question_id?: string; quote?: string }[];
  [key: string]: unknown;
}

export interface Report {
  request_id: string;
  report_id: string;
  version: number;
  reason: string;
  final: boolean;
  generated_at: string;
  subject: { source: string; display_name_fa?: string | null; display_name_en?: string | null };
  sections: ReportSection[];
  summary?: {
    id: string | null;
    version: number;
    status: string;
    generated_by: string;
    points: SummaryPoint[];
    completed_count?: number;
    total_count?: number;
    note?: Bilingual | null;
  } | null;
  candidate_notes: { at?: string; text: string }[];
  disputes_open: number;
  candidate_copy_at?: string | null;
  watermark?: { viewer: string; at: string };
}

export interface TimelineEntry {
  at: string;
  event: string;
  channel?: string;
  type?: string;
  checks?: number;
  version?: number;
  reason?: string;
}

export interface CredentialView {
  id: string;
  type: string;
  title: Bilingual | string | null;
  assurance_level: Assurance;
  issued_at: string;
  expires_at: string | null;
  status: "active" | "suspended" | "expired" | "revoked";
  visibility: boolean;
  environment: string;
  format: string;
  source_check_id: string | null;
  fields: string[];
  claims?: Record<string, unknown>;
  shares?: { id: string; status: string; expires_at: string; view_count: number }[];
  never_disclosable?: string[];
}

export interface Presentation {
  share: { id: string; expires_at: string; audience: string };
  issuer: { did: string; name: string };
  credentials: {
    id: string;
    type: string;
    title: Bilingual | string | null;
    assurance_level: Assurance;
    environment: string;
    issued_at: string;
    expires_at: string | null;
    status: string;
    claims: Record<string, unknown>;
    sd_jwt: string;
    checks: { signature: boolean; revoked: boolean; suspended: boolean; expired: boolean };
  }[];
  sandbox: boolean;
}

export interface OpsTask {
  id: string;
  kind: string;
  status: string;
  priority: number;
  check_id: string | null;
  dispute_id: string | null;
  assignee: string | null;
  second_approver: string | null;
  needs_two_person: boolean;
  sla_due_at: string | null;
  context: Record<string, unknown>;
  proposal: Record<string, unknown> | null;
  created_at: string;
  check?: { type: string; status: string; method: string | null; environment: string };
  claims?: Record<string, unknown>;
  files?: unknown[];
}

export interface ProviderView {
  id: string;
  kind: string;
  priority: number;
  status: "healthy" | "degraded" | "down" | "disabled";
  unit_cost: number | null;
  daily_quota: number | null;
  used_today: number;
  sandbox: boolean;
  failures: number;
  last_latency_ms: number | null;
  circuit_open: boolean;
}

/** Text of a bilingual value for the reader's language. */
export function pick(value: Bilingual | string | null | undefined, locale: string): string {
  if (!value) return "";
  if (typeof value === "string") return value;
  return locale === "en" ? value.en || value.fa : value.fa || value.en;
}
