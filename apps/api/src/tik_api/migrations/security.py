"""Row-Level Security, the consent trigger and checks that every schema revision carries (spec §5).

Kept apart from the generated table definitions so the revision stays readable and the policies are
reviewed in one place.
"""

from alembic import op

from tik_api.migrations.rls import disable_rls, enable_rls

RLS_TABLES = (
    "subjects", "verification_requests", "checks", "check_consents", "claims", "check_jobs", "uploads",
    "candidate_invites", "employment_confirmations", "referees", "reference_responses",
    "reference_summaries", "ops_tasks", "reports", "disputes", "candidate_notices", "credentials",
    "shares", "share_views", "org_settings", "user_settings", "report_readers",
)  # fmt: skip


def apply_security() -> None:
    for table in RLS_TABLES:
        enable_rls(table)
    # standard packages (tenant "platform") are readable by every organisation; custom ones only by theirs
    op.execute("ALTER TABLE packages ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE packages FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY tenant_isolation ON packages "
        "USING (tenant_id IN (current_setting('app.tenant_id', true), 'platform') "
        "OR current_setting('app.bypass_rls', true) = 'on') "
        "WITH CHECK (tenant_id = current_setting('app.tenant_id', true) "
        "OR current_setting('app.bypass_rls', true) = 'on')"
    )
    # A check job exists only for a check with an active consent: the foreign key makes the consent
    # mandatory, this trigger refuses a revoked one and a consent that does not cover the check.
    op.execute(
        """
        CREATE FUNCTION check_jobs_require_active_consent() RETURNS trigger AS $$
        DECLARE c record;
        BEGIN
          SELECT revoked_at, check_ids INTO c FROM check_consents WHERE id = NEW.consent_id;
          IF NOT FOUND OR c.revoked_at IS NOT NULL THEN
            RAISE EXCEPTION 'consent_required: no active consent for check %', NEW.check_id
              USING ERRCODE = '23514';
          END IF;
          IF NOT (c.check_ids ? NEW.check_id) THEN
            RAISE EXCEPTION 'consent_required: consent does not cover check %', NEW.check_id
              USING ERRCODE = '23514';
          END IF;
          RETURN NEW;
        END $$ LANGUAGE plpgsql
        """
    )
    op.execute(
        "CREATE TRIGGER check_jobs_consent BEFORE INSERT ON check_jobs "
        "FOR EACH ROW EXECUTE FUNCTION check_jobs_require_active_consent()"
    )


def remove_security() -> None:
    op.execute("DROP TRIGGER IF EXISTS check_jobs_consent ON check_jobs")
    op.execute("DROP FUNCTION IF EXISTS check_jobs_require_active_consent()")
    op.execute("DROP POLICY IF EXISTS tenant_isolation ON packages")
    for table in RLS_TABLES:
        disable_rls(table)
