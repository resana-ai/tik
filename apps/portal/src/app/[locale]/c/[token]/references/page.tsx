import { ArrowLeft } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { Input } from "@resana/ui/input";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { Field } from "@/components/field";
import { codeParam, ProblemAlert } from "@/components/problem";
import { Submit } from "@/components/submit";
import { Link } from "@/i18n/navigation";
import { call, hasSession } from "@/lib/api";
import { signIn } from "@/lib/nav";
import { addReferees, fixReferee } from "../../actions";

interface Invite {
  request_id: string;
  checks: { id: string; type: string; status: string; consent_id?: string | null }[];
}
interface Referee {
  id: string;
  relationship: string;
  status: string;
  name?: string | null;
  company?: string | null;
  contact_masked?: string | null;
}

const select = "h-10 w-full rounded-control border border-line-strong bg-surface px-3 text-sm";
const RELATIONSHIPS = ["manager", "peer", "report", "client"];

export default async function ReferencesPage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; token: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  const q = await searchParams;
  const path = `/c/${token}/references`;
  if (!(await hasSession())) return signIn(path);
  const t = await getTranslations("references");
  const s = await getTranslations("status");
  const invite = await call<Invite>("GET", `/v1/candidate-invites/${token}`, {
    anonymous: true,
    query: { lang: locale },
  });
  const reference = invite.data?.checks.find((c) => c.type === "reference" && c.consent_id);
  if (!invite.ok || !invite.data || !reference)
    return (
      <Alert tone="warning" title={t("notNowTitle")}>
        {t("notNowBody")}
      </Alert>
    );
  const listed = await call<{ items: Referee[] }>(
    "GET",
    `/v1/verification-requests/${invite.data.request_id}/references`,
  );
  if (listed.status === 401) return signIn(path);
  const referees = listed.data?.items ?? [];
  const done = codeParam(q.done);
  const rows = [1, 2, 3, 4, 5];
  return (
    <>
      <h1 className="text-xl font-bold">{t("title")}</h1>
      <p className="text-sm text-muted">{t("intro")}</p>
      <ProblemAlert code={codeParam(q.error)} />
      {done ? <Alert tone="success">{t(`done.${done}` as "done.added")}</Alert> : null}
      {referees.length > 0 ? (
        <section aria-labelledby="listed" className="space-y-3">
          <h2 id="listed" className="font-bold">
            {t("yourReferees")}
          </h2>
          {referees.map((r) => (
            <Card key={r.id} className="space-y-2 p-4">
              <div className="flex items-center justify-between gap-2">
                <p className="font-medium">
                  {r.name ?? t(`relationships.${r.relationship}` as "relationships.manager")}
                </p>
                <Badge tone={r.status === "submitted" ? "product" : r.status === "bounced" ? "warning" : "neutral"} dot>
                  {s.has(r.status) ? s(r.status) : r.status}
                </Badge>
              </div>
              <p className="text-sm text-muted">
                {t(`relationships.${r.relationship}` as "relationships.manager")}
                {r.company ? ` · ${r.company}` : ""}{" "}
                {r.contact_masked ? <bdi dir="ltr">· {r.contact_masked}</bdi> : null}
              </p>
              {r.status === "bounced" ? (
                <form action={fixReferee} className="space-y-2">
                  <input type="hidden" name="token" value={token} />
                  <input type="hidden" name="reference_id" value={r.id} />
                  <Alert tone="warning">{t("bounced")}</Alert>
                  <Field id={`fix-${r.id}`} label={t("newContact")}>
                    <Input id={`fix-${r.id}`} name="contact" required ltr />
                  </Field>
                  <Submit size="sm">{t("fix")}</Submit>
                </form>
              ) : null}
            </Card>
          ))}
          <p className="text-sm text-muted">{t("answersPrivate")}</p>
        </section>
      ) : (
        <Card className="p-5">
          <form action={addReferees} className="space-y-6">
            <input type="hidden" name="token" value={token} />
            <input type="hidden" name="request_id" value={invite.data.request_id} />
            <Alert tone="info">{t("rules")}</Alert>
            {rows.map((n) => (
              <fieldset key={n} className="space-y-3" disabled={false}>
                <legend className="font-bold">
                  {t("referee", { n: String(n) })}
                  {n > 2 ? ` (${t("optional")})` : ""}
                </legend>
                <Field id={`name_${n}`} label={t("name")}>
                  <Input id={`name_${n}`} name={`name_${n}`} required={n <= 2} autoComplete="off" />
                </Field>
                <Field id={`relationship_${n}`} label={t("relationship")}>
                  <select id={`relationship_${n}`} name={`relationship_${n}`} className={select} defaultValue="manager">
                    {RELATIONSHIPS.map((x) => (
                      <option key={x} value={x}>
                        {t(`relationships.${x}` as "relationships.manager")}
                      </option>
                    ))}
                  </select>
                </Field>
                <Field id={`company_${n}`} label={t("company")}>
                  <Input id={`company_${n}`} name={`company_${n}`} autoComplete="off" />
                </Field>
                <Field id={`contact_${n}`} label={t("contact")} hint={t("contactHint")}>
                  <Input id={`contact_${n}`} name={`contact_${n}`} required={n <= 2} ltr autoComplete="off" />
                </Field>
              </fieldset>
            ))}
            <Submit size="lg" block>
              {t("send")}
            </Submit>
          </form>
        </Card>
      )}
      <Button asChild variant="ghost">
        <Link href={`/c/${token}`}>
          <ArrowLeft aria-hidden className="rtl:rotate-180" /> {t("back")}
        </Link>
      </Button>
    </>
  );
}
