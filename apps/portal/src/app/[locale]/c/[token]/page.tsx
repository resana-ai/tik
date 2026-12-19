import { IdCard, LogIn, Users } from "lucide-react";
import { Alert } from "@resana/ui/alert";
import { Badge } from "@resana/ui/badge";
import { Button } from "@resana/ui/button";
import { Card } from "@resana/ui/card";
import { getTranslations, setRequestLocale } from "next-intl/server";
import { CheckDecisions } from "@/components/check-decisions";
import { CodeForm } from "@/components/code-form";
import { codeParam, ProblemAlert } from "@/components/problem";
import { Submit } from "@/components/submit";
import { Link } from "@/i18n/navigation";
import { call, hasSession } from "@/lib/api";
import { confirmedReceipt, readFlow } from "@/lib/flow";
import { formatter } from "@/lib/format";
import { confirmConsent, confirmRevoke, declineInvite, sendConsentCode, sendRevokeCode } from "../actions";

interface Invite {
  request_id: string;
  organization: { id: string; name: string };
  purpose: string;
  role_title?: string | null;
  status: string;
  expires_at: string;
  official_domain: string;
  checks: {
    id: string;
    type: string;
    status: string;
    consent: { body: string; version: number | string };
    consent_id?: string | null;
    revocable: boolean;
  }[];
  revocation_note: { fa: string; en: string };
}

const WAITING_FOR_YOU = new Set(["awaiting_input"]);

export default async function InvitePage({
  params,
  searchParams,
}: {
  params: Promise<{ locale: string; token: string }>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { locale, token } = await params;
  setRequestLocale(locale);
  const q = await searchParams;
  const t = await getTranslations("invite");
  const k = await getTranslations("kinds");
  const s = await getTranslations("status");
  const f = formatter(locale);
  const answer = await call<Invite>("GET", `/v1/candidate-invites/${token}`, {
    anonymous: true,
    query: { lang: locale },
  });
  const done = q.error || q.step ? undefined : await confirmedReceipt(token, codeParam(q.done));
  if (!answer.ok || !answer.data) {
    // Declining or withdrawing the last active check can close the invitation.
    // A valid receipt still confirms that action without revealing any check details.
    if (answer.status === 410 && (done === "declined" || done === "declineSelected" || done === "revoked")) {
      return <Alert tone="success">{t(`done.${done}`)}</Alert>;
    }
    return <Gone />;
  }
  const invite = answer.data;
  const signedIn = await hasSession();
  const path = `/c/${token}`;
  const step = codeParam(q.step);
  const checkLabel = (check: Invite["checks"][number]) => {
    const name = k(check.type as "identity");
    const sameKind = invite.checks.filter((c) => c.type === check.type);
    return sameKind.length === 1 ? name : `${name} · ${f.digits(sameKind.indexOf(check) + 1)}`;
  };
  const pending = invite.checks
    .filter((c) => c.status === "pending_consent")
    .map((check) => ({
      id: check.id,
      label: checkLabel(check),
      body: check.consent.body,
    }));
  const labels = { later: t("later"), agree: t("agree"), decline: t("decline") };
  const flow =
    step === "code" ? await readFlow("consent", token) : step === "revoke" ? await readFlow("revoke", token) : null;
  const closed = ["expired", "cancelled"].includes(invite.status);
  const purpose = t(`purposes.${invite.purpose}` as "purposes.pre_employment");

  return (
    <>
      <ProblemAlert code={codeParam(q.error)} />
      {done ? <Alert tone="success">{t(`done.${done}`)}</Alert> : null}
      <Card tone="flow" className="space-y-2 p-5">
        <p className="text-sm text-muted">{t("whoAsks")}</p>
        <h1 className="text-xl font-bold">{invite.organization.name}</h1>
        <p>
          {t("asks", { purpose })}
          {invite.role_title ? <> {t("forRole", { role: invite.role_title })}</> : null}
        </p>
        <p>{t("recipient", { organization: invite.organization.name })}</p>
        <p className="text-sm text-muted">{t("validUntil", { date: f.dateTime(invite.expires_at) })}</p>
      </Card>
      <Alert tone="info" title={t("phishingTitle")}>
        {t("phishingBody", { domain: invite.official_domain })}
      </Alert>

      {closed ? (
        <Alert tone="warning" title={t("closedTitle")}>
          {t("closedBody")}
        </Alert>
      ) : null}

      {flow?.challenge_id && flow.data?.lang === locale && step === "code" ? (
        <Card className="space-y-3 p-5">
          <h2 className="font-bold">{t("codeTitle")}</h2>
          <p className="text-sm">{t("codeBody")}</p>
          <CheckDecisions checks={pending} labels={labels} confirmed={flow.data} />
          <CodeForm
            action={confirmConsent}
            hidden={{ token }}
            destination={flow.destination_masked}
            label={t("giveConsent")}
            cancelHref={path}
          />
        </Card>
      ) : flow?.challenge_id && step === "revoke" ? (
        <Card className="space-y-3 p-5">
          <h2 className="font-bold">{t("revokeCodeTitle")}</h2>
          <CodeForm
            action={confirmRevoke}
            hidden={{ token }}
            destination={flow.destination_masked}
            label={t("revokeConfirm")}
            cancelHref={path}
          />
        </Card>
      ) : (
        <>
          <section aria-labelledby="checks" className="space-y-3">
            <h2 id="checks" className="text-lg font-bold">
              {t("checksTitle")}
            </h2>
            {invite.checks.map((check) => {
              const open = check.status === "pending_consent" && !closed;
              return (
                <Card key={check.id} className="space-y-3 p-5">
                  <div className="flex items-start justify-between gap-2">
                    <h3 className="font-bold">{checkLabel(check)}</h3>
                    <Badge
                      tone={check.status === "completed" ? "product" : check.status === "declined" ? "neutral" : "info"}
                      dot
                    >
                      {s.has(check.status) ? s(check.status) : check.status}
                    </Badge>
                  </div>
                  <details open={open} className="rounded-control bg-sunken p-3 text-sm">
                    <summary className="cursor-pointer font-medium">{t("whatItSays")}</summary>
                    <p className="mt-2 whitespace-pre-line leading-7">{check.consent.body}</p>
                  </details>
                  {WAITING_FOR_YOU.has(check.status) ? (
                    <Button asChild>
                      <Link href={`${path}/checks/${check.id}`}>
                        <IdCard aria-hidden /> {t("giveDetails")}
                      </Link>
                    </Button>
                  ) : null}
                  {check.type === "reference" && check.consent_id && !closed ? (
                    <Button asChild variant="outline">
                      <Link href={`${path}/references`}>
                        <Users aria-hidden /> {t("manageReferees")}
                      </Link>
                    </Button>
                  ) : null}
                  {check.revocable ? (
                    <form action={sendRevokeCode}>
                      <input type="hidden" name="token" value={token} />
                      <input type="hidden" name="consent_id" value={check.consent_id ?? ""} />
                      <Submit variant="ghost" size="sm">
                        {t("withdraw")}
                      </Submit>
                    </form>
                  ) : null}
                </Card>
              );
            })}
          </section>

          {pending.length > 0 && !closed ? (
            <section aria-labelledby="decide" className="space-y-3">
              <h2 id="decide" className="text-lg font-bold">
                {t("decideTitle")}
              </h2>
              <Alert tone="warning">{locale === "en" ? invite.revocation_note.en : invite.revocation_note.fa}</Alert>
              {signedIn ? (
                <form action={sendConsentCode} className="space-y-4">
                  <input type="hidden" name="token" value={token} />
                  <CheckDecisions checks={pending} labels={labels} />
                  <p className="text-sm text-muted">{t("eachSeparately")}</p>
                  <Submit size="lg" block>
                    {t("sendCode")}
                  </Submit>
                </form>
              ) : (
                <Card className="space-y-3 p-5">
                  <p>{t("signInBody")}</p>
                  <Button asChild size="lg" block>
                    <a
                      href={`/api/auth/login?returnTo=${encodeURIComponent(locale === "fa" ? path : `/${locale}${path}`)}`}
                      referrerPolicy="no-referrer"
                      rel="noreferrer"
                    >
                      <LogIn aria-hidden /> {t("signIn")}
                    </a>
                  </Button>
                </Card>
              )}
              {pending.length === invite.checks.length && !signedIn ? (
                <form action={declineInvite}>
                  <input type="hidden" name="token" value={token} />
                  <Submit variant="ghost" block>
                    {t("declineAll")}
                  </Submit>
                </form>
              ) : null}
            </section>
          ) : null}
        </>
      )}
    </>
  );
}

async function Gone() {
  const t = await getTranslations("invite");
  return (
    <Alert tone="warning" title={t("goneTitle")}>
      {t("goneBody")}
    </Alert>
  );
}
