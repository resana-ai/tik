import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Card } from "@resana/ui/card";
import { SectionTitle } from "@resana/ui/section-title";
import { BookOpenText, Sparkles } from "lucide-react";
import { getLocale, getTranslations } from "next-intl/server";
import { Assurance, SandboxBadge, Status } from "@/components/status";
import { formatter, type Formatter } from "@/lib/format";
import { pick, type Report, type ReportSection } from "@/lib/types";

const labels = () => getTranslations("report");
type ReportContext = { t: Awaited<ReturnType<typeof labels>>; f: Formatter };

function Pairs({ title, data }: { title: string; data: Record<string, unknown> | undefined }) {
  if (!data || Object.keys(data).length === 0) return null;
  return (
    <div className="min-w-0 wrap-anywhere">
      <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-muted">{title}</h4>
      <dl className="space-y-0.5 text-sm">
        {Object.entries(data).map(([key, value]) => (
          <div key={key} className="flex flex-wrap gap-x-2">
            <dt className="text-muted">{key}</dt>
            <dd className="min-w-0 num-latin" dir="auto">
              {typeof value === "object" ? JSON.stringify(value) : String(value)}
            </dd>
          </div>
        ))}
      </dl>
    </div>
  );
}

export async function SectionEvidence({ section }: { section: ReportSection }) {
  const t = await getTranslations("report");
  const f = formatter(await getLocale());
  return <Evidence section={section} t={t} f={f} />;
}

function Evidence({ section, t, f }: ReportContext & { section: ReportSection }) {
  if (!section.source && !section.method && !section.completed_at) return null;
  return (
    <dl className="grid gap-3 border-t border-line pt-3 text-sm sm:grid-cols-3">
      <div className="min-w-0">
        <dt className="text-xs text-muted">{t("sourceLabel")}</dt>
        <dd className="mt-1 break-words">
          <bdi>{section.source || t("notRecorded")}</bdi>
        </dd>
      </div>
      {section.method ? (
        <div className="min-w-0">
          <dt className="text-xs text-muted">{t("methodLabel")}</dt>
          <dd className="mt-1 break-words">
            <bdi>{section.method}</bdi>
          </dd>
        </div>
      ) : null}
      {section.completed_at ? (
        <div>
          <dt className="text-xs text-muted">{t("completedLabel")}</dt>
          <dd className="mt-1">
            <time dateTime={section.completed_at}>{f.dateTime(section.completed_at)}</time>
          </dd>
        </div>
      ) : null}
    </dl>
  );
}

function Section({
  section,
  audience,
  title,
  t,
  f,
}: ReportContext & { section: ReportSection; audience: "employer" | "candidate"; title: string }) {
  const locale = f.locale;
  const body = pick(section.explanation, locale);
  return (
    <Card className="space-y-3 p-5 print:break-inside-avoid" data-testid={`section-${section.type}`}>
      <div className="flex flex-wrap items-center gap-2">
        <h3 className="text-lg font-semibold">{title}</h3>
        <Status value={section.result ?? section.status} />
        <Assurance value={section.assurance_level} />
        <SandboxBadge environment={section.environment} />
      </div>
      {section.environment === "sandbox" ? <Alert tone="warning">{t("sandboxNote")}</Alert> : null}
      {body ? <p className="text-sm">{body}</p> : null}
      {section.note ? <p className="text-sm text-muted">{pick(section.note, locale)}</p> : null}
      <div className="grid gap-4 sm:grid-cols-2">
        <Pairs title={t("claimed")} data={section.claimed} />
        <Pairs title={t("verified")} data={section.verified} />
      </div>
      <Evidence section={section} t={t} f={f} />
      {section.type === "reference" && audience === "employer" ? <References section={section} t={t} f={f} /> : null}
      {section.type === "reference" && audience === "candidate" && section.total_count ? (
        <p className="text-sm text-muted">
          {t("candidateReferenceNote", {
            done: f.digits(section.completed_count ?? 0),
            total: f.digits(section.total_count),
          })}
        </p>
      ) : null}
    </Card>
  );
}

function References({ section, t, f }: ReportContext & { section: ReportSection }) {
  if (!section.referees?.length) return null;
  return (
    <div className="space-y-3">
      <h4 className="font-semibold">
        {t("references", {
          done: f.digits(section.completed_count ?? 0),
          total: f.digits(section.total_count ?? section.referees.length),
        })}
      </h4>
      <ul className="space-y-3">
        {section.referees.map((referee) => (
          <li
            key={referee.id}
            tabIndex={-1}
            className="scroll-mt-24 rounded-control border border-line p-3 focus-visible:outline-2 focus-visible:outline-ring"
            id={`ref-${referee.id}`}
          >
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-medium">{referee.name}</span>
              <Badge>{t(`relationships.${referee.relationship}` as "relationships.manager")}</Badge>
              {referee.company ? <span className="text-xs text-muted">{referee.company}</span> : null}
              <Status value={referee.status} />
              {referee.flags.map((flag) => (
                <Badge key={flag} tone="warning">
                  {t.has(`flags.${flag}`) ? t(`flags.${flag}`) : flag}
                </Badge>
              ))}
            </div>
            {referee.answers?.length ? (
              <dl className="mt-3 space-y-2 text-sm">
                {referee.answers.map((a) => (
                  <div key={a.question_id} className="wrap-anywhere">
                    <dt className="text-muted">{a.question}</dt>
                    <dd>
                      {typeof a.answer === "string" || typeof a.answer === "number"
                        ? a.answer
                        : JSON.stringify(a.answer)}
                    </dd>
                  </div>
                ))}
              </dl>
            ) : null}
          </li>
        ))}
      </ul>
      <p className="text-xs text-muted">{t("redactionNote")}</p>
    </div>
  );
}

/** One report, for the employer (with the referees) or the candidate (their copy, without them). */
export async function ReportView({ report, audience }: { report: Report; audience: "employer" | "candidate" }) {
  const [t, k, locale] = await Promise.all([labels(), getTranslations("kinds"), getLocale()]);
  const f = formatter(locale);
  const references = new Map(
    audience === "employer"
      ? report.sections.flatMap((section) =>
          section.type === "reference" ? (section.referees ?? []).map((ref) => [ref.id, ref.name] as const) : [],
        )
      : [],
  );
  const name = pick(
    {
      fa: report.subject.display_name_fa ?? "",
      en: report.subject.display_name_en ?? report.subject.display_name_fa ?? "",
    },
    locale,
  );
  return (
    <div className="min-w-0 space-y-5 wrap-anywhere">
      <Card className="flex flex-wrap items-center justify-between gap-3 p-5 print:break-inside-avoid">
        <div>
          <p className="text-xs text-muted">{t("subject")}</p>
          <p className="text-xl font-bold">{name || "—"}</p>
          <p className="text-xs text-muted">
            {report.subject.source === "verified_identity" ? t("nameVerified") : t("nameTyped")}
          </p>
        </div>
        <div className="text-end text-sm text-muted">
          <p>{t("version", { version: f.digits(report.version) })}</p>
          <p>{f.dateTime(report.generated_at)}</p>
          <p>{report.final ? t("final") : t("partial")}</p>
        </div>
      </Card>
      {report.disputes_open > 0 ? (
        <Alert tone="warning" title={t("disputeTitle")}>
          {t("disputeBody", { count: f.digits(report.disputes_open) })}
        </Alert>
      ) : null}
      {report.sections.map((section) => (
        <Section key={section.check_id} section={section} audience={audience} t={t} f={f} title={k(section.type)} />
      ))}
      {audience === "employer" && report.summary ? (
        <Card className="space-y-3 p-5 print:break-inside-avoid" data-testid="reference-summary">
          <div className="flex flex-wrap items-center gap-2">
            <SectionTitle as="h3" className="text-lg font-semibold">
              {t("summary")}
            </SectionTitle>
            <p className="flex min-w-0 items-start gap-2 text-sm text-muted">
              {report.summary.generated_by === "rules" ? (
                <BookOpenText aria-hidden className="mt-1 size-4 shrink-0" />
              ) : (
                <Sparkles aria-hidden className="mt-1 size-4 shrink-0" />
              )}
              {report.summary.generated_by === "rules" ? t("summaryRules") : t("summaryAi")}
            </p>
          </div>
          {report.summary.status !== "ready" ? (
            <p className="text-sm text-muted">{pick(report.summary.note, locale) || t("summaryNotReady")}</p>
          ) : (
            <ol className="list-decimal space-y-2 ps-5 text-sm">
              {report.summary.points.map((point, i) => (
                <li key={i}>
                  {point.text}
                  {point.citations?.length ? (
                    <span className="ms-2 inline-flex flex-wrap gap-1 align-middle">
                      {point.citations.map((c, j) => {
                        const referee = c.referee_id && references.get(c.referee_id);
                        return referee ? (
                          <a
                            key={j}
                            href={`#ref-${c.referee_id}`}
                            aria-label={t("citation", { name: referee })}
                            className="inline-flex min-h-11 min-w-11 items-center justify-center rounded bg-surface-2 px-2 text-sm text-product-fg underline underline-offset-4"
                          >
                            [{f.digits(j + 1)}] <bdi className="ms-1">{referee}</bdi>
                          </a>
                        ) : (
                          <span key={j} className="text-xs text-muted">
                            {t("citationUnavailable")}
                          </span>
                        );
                      })}
                    </span>
                  ) : null}
                </li>
              ))}
            </ol>
          )}
          <p className="text-xs text-muted">{t("summaryDisclaimer")}</p>
        </Card>
      ) : null}
      {report.candidate_notes.length > 0 ? (
        <Card className="space-y-2 p-5 print:break-inside-avoid">
          <SectionTitle as="h3" className="text-lg font-semibold">
            {t("candidateNotes")}
          </SectionTitle>
          {report.candidate_notes.map((note, i) => (
            <blockquote key={i} className="border-s-2 border-line ps-3 text-sm">
              {note.text}
            </blockquote>
          ))}
        </Card>
      ) : null}
      {audience === "candidate" ? (
        <p className="text-xs text-muted">{t("candidateCopy")}</p>
      ) : report.watermark ? (
        <p className="text-xs text-muted">
          {t("watermark", { viewer: report.watermark.viewer, at: f.dateTime(report.watermark.at) })}
        </p>
      ) : null}
      <p className="text-xs text-muted">{t("disclaimer")}</p>
    </div>
  );
}
