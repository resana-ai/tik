"""What a person does in Tik's pages, for the assistant: one line, one tool (``registry.py``).

``COVERED`` and ``NO_TOOL`` name the other routes; ``tests/unit/test_agent_actions.py`` compares the
three lists with the API, and docs/agent-actions.md is printed from here by
``python -m tik_api.mcp.actions``.
"""

from tik_api.mcp import Authority
from tik_api.mcp.registry import Action, table
from tik_api.security import ASSISTANT_SCOPES

READ, WRITE, OUTWARD, CRITICAL = Authority
# identity numbers, contacts and addresses that are keys never reach the model
HIDDEN = frozenset({"national_id", "national_id_masked", "mobile", "phone", "email", "contact", "token", "invite_token", "invite_url", "link", "share_url", "sd_jwt", "vc", "inputs", "device_id"})  # fmt: skip

PACKAGES, ORG = "tik.packages:read", "tik.org:write"
ASK_R, ASK_W, REPORTS = "tik.requests:read", "tik.requests:write", "tik.reports:read"
CHECKS, CONSENTS = "tik.checks:write", "tik.consents:write"
WALLET_R, WALLET_W, SHARES = "tik.credentials:read", "tik.credentials:write", "tik.shares:write"

REQUEST, MINE = "/requests/{request_id}", "/me/requests/{request_id}"
CARD, SHARE = "/wallet/credentials/{credential_id}", "/wallet/shares/{share_id}"

ACTIONS = (
    # a company: packages and requests
    Action("get_verification_package", READ, PACKAGES, "GET /packages/{package_id}", "/packages", "Read which checks a ready verification package has, its price and how long it takes."),
    Action("create_verification_package", WRITE, ORG, "POST /org/packages", "/packages", "Make the company's own package of background checks.", undo="archive_verification_package"),
    Action("update_verification_package", WRITE, ORG, "PATCH /org/packages/{package_id}", "/packages", "Edit the company's own package of checks. Requests already sent keep theirs.", undo="update_verification_package with the values in 'before'", current="/org/packages"),
    Action("archive_verification_package", WRITE, ORG, "DELETE /org/packages/{package_id}", "/packages", "Archive the company's own package of checks.", undo="create_verification_package with the same checks"),
    Action("list_verification_requests", READ, ASK_R, "GET /verification-requests", "/requests", "List the background checks the company asked for and their state.", row="/requests/{id}"),
    Action("get_verification_request", READ, ASK_R, "GET /verification-requests/{request_id}", REQUEST, "Read one background check request: candidate, checks and state."),
    Action("get_verification_timeline", READ, ASK_R, "GET /verification-requests/{request_id}/timeline", REQUEST, "See step by step what happened in a background check request."),
    Action("list_report_versions", READ, REPORTS, "GET /verification-requests/{request_id}/report/versions", "/reports/{request_id}", "List the versions of a verification report, for example after a correction."),
    Action("cancel_verification_request", OUTWARD, ASK_W, "POST /verification-requests/{request_id}/cancel", REQUEST, "Cancel a background check request. The candidate is told."),
    Action("remind_verification_candidate", OUTWARD, ASK_W, "POST /verification-requests/{request_id}/remind", REQUEST, "Remind a candidate who has not answered a request for background checks."),
    Action("send_candidate_notice", OUTWARD, ASK_W, "POST /verification-requests/{request_id}/candidate-notices", REQUEST, "Tell the candidate about a finding in the report, so that they can answer before a decision. response_days are the working days they get.", must=("response_days",)),
    Action("allow_report_reader", CRITICAL, ASK_W, "POST /verification-requests/{request_id}/readers", REQUEST, "Allow a colleague to read a candidate's verification report."),
    Action("remove_report_reader", CRITICAL, ASK_W, "DELETE /verification-requests/{request_id}/readers/{user_id}", REQUEST, "Take away a colleague's right to read a verification report."),
    Action("get_company_settings", READ, ORG, "GET /org/settings", "/settings", "Read the company's verification settings: default package, days to answer, who reads reports."),
    Action("update_company_settings", CRITICAL, ORG, "PATCH /org/settings", "/settings", "Change the company's verification settings, who reads reports or how it is billed."),
    Action("get_verification_usage", READ, ORG, "GET /org/usage", "/settings", "See how many checks the company used in a month and what they cost."),
    Action("export_verification_requests", CRITICAL, ORG, "GET /org/requests/export", "/requests", "Export the company's verification requests to a file. The person downloads it on the page."),
    # a candidate: requests about them
    Action("list_requests_about_me", READ, ASK_R, "GET /me/requests", "/me/requests", "List which companies asked to check the person's background.", row="/me/requests/{id}"),
    Action("get_report_about_me", READ, ASK_R, "GET /me/requests/{request_id}/report", MINE, "Read the report a company received about the person."),
    Action("list_my_consents", READ, ASK_R, "GET /consents", "/me/requests", "List what the person allowed to be checked, by whom and until when."),
    Action("withdraw_my_consent", CRITICAL, CONSENTS, "DELETE /consents/{consent_id}", "/me/requests", "Withdraw the person's consent to a background check. Open checks stop."),
    Action("list_my_referees", READ, CHECKS, "GET /verification-requests/{request_id}/references", MINE, "List the referees the person named and whether they answered."),
    Action("name_my_referees", OUTWARD, CHECKS, "POST /verification-requests/{request_id}/references", MINE, "Name the people who can give a reference. Each gets a message."),
    Action("replace_my_referee", OUTWARD, CHECKS, "PATCH /references/{reference_id}", "/me/requests", "Correct a referee's contact or name somebody else instead."),
    Action("use_credential_for_check", OUTWARD, CHECKS, "POST /checks/{check_id}/fulfill-with-credential", "/me/requests", "Answer a company's check with a credential from the person's wallet."),
    Action("save_check_to_wallet", WRITE, CHECKS, "POST /checks/{check_id}/add-to-wallet", "/wallet", "Keep the result of a finished check as a credential in the person's wallet.", undo="delete it on the credential's page"),
    Action("get_notice", READ, ASK_R, "GET /candidate-notices/{notice_id}", "/me/requests", "Read a notice from a company about a finding in the person's report."),
    Action("answer_notice", OUTWARD, CHECKS, "POST /candidate-notices/{notice_id}/responses", "/me/requests", "Answer a company's notice about a finding in the person's report."),
    Action("dispute_check", OUTWARD, CHECKS, "POST /disputes", "/me/requests", "Object to a wrong result of a check about the person. Resana looks at it again.", undo="withdraw_dispute"),
    Action("get_dispute", READ, ASK_R, "GET /disputes/{dispute_id}", "/me/requests", "See what became of an objection to a check."),
    Action("withdraw_dispute", OUTWARD, CHECKS, "DELETE /disputes/{dispute_id}", "/me/requests", "Take back an objection to a check."),
    # a person's wallet
    Action("verify_my_identity", CRITICAL, CHECKS, "POST /identity-checks", "/wallet/verify/identity", "Verify the person's own identity. They type the national number and the code themselves.", only=("lang",)),
    Action("get_identity_check", READ, CHECKS, "GET /identity-checks/{check_id}", "/wallet/verify/identity", "See how far the check of the person's own identity is."),
    Action("start_self_check", CRITICAL, CHECKS, "POST /self-checks", "/wallet/verify/{type}", "Verify the person's own degree, job or certificate. They give the documents and agree on the page.", only=("type", "lang")),
    Action("list_self_checks", READ, CHECKS, "GET /self-checks", "/wallet", "List the checks the person started about themselves."),
    Action("get_self_check", READ, CHECKS, "GET /self-checks/{check_id}", "/wallet", "See how far one check the person started about themselves is."),
    Action("search_universities", READ, CHECKS, "GET /universities", "/wallet/verify/degree", "Search the universities whose degrees can be verified."),
    Action("get_credential", READ, WALLET_R, "GET /me/credentials/{credential_id}", CARD, "Read one verified credential of the person."),
    Action("set_credential_visibility", OUTWARD, WALLET_W, "PATCH /me/credentials/{credential_id}", CARD, "Show or hide a verified credential on the person's profile.", undo="set_credential_visibility with the earlier value"),
    Action("renew_credential", CRITICAL, WALLET_W, "POST /me/credentials/{credential_id}/renew", CARD, "Renew a verified credential that expires. The check runs again and can cost money."),
    Action("delete_credential", CRITICAL, WALLET_W, "DELETE /me/credentials/{credential_id}", CARD, "Delete a verified credential for good."),
    Action("export_credential", CRITICAL, WALLET_W, "GET /me/credentials/{credential_id}/export", CARD, "Download a verified credential as a file. The person takes it on the page."),
    Action("get_profile_verification", READ, WALLET_R, "GET /me/profile-state", "/wallet", "See which parts of the person's profile are verified."),
    Action("list_shares", READ, WALLET_R, "GET /shares", "/wallet/shares", "List the links by which the person shared credentials and until when they work.", row="/wallet/shares/{id}"),
    Action("get_share", READ, WALLET_R, "GET /shares/{share_id}", SHARE, "Read what one share link shows and to whom."),
    Action("list_share_views", READ, WALLET_R, "GET /shares/{share_id}/views", SHARE, "See when a shared credential was opened."),
    Action("confirm_share", CRITICAL, SHARES, "POST /shares/{share_id}/confirm", SHARE, "Confirm a share of credentials with the one-time code. Only the person types it."),
    Action("get_my_settings", READ, WALLET_R, "GET /me/settings", "/settings", "Read the person's language, notices and how long share links work."),
    Action("update_my_settings", WRITE, WALLET_W, "PATCH /me/settings", "/settings", "Change the person's language, notices or how long share links work.", undo="update_my_settings with the earlier values", without=("profile_badges",)),
    Action("export_my_data", CRITICAL, WALLET_R, "GET /me/export", "/settings", "Download everything Tik keeps about the person. The file is taken on the page."),
)  # fmt: skip

# routes behind the six tools of tools.py, or shown by another tool
COVERED = {
    "GET /packages": "list_verification_packages",
    "GET /org/packages": "list_verification_packages",
    "POST /verification-requests": "request_verification",
    "GET /verification-requests/{request_id}/report": "get_verification_report",
    "GET /me/credentials": "list_my_credentials",
    "POST /shares": "share_credential",
    "DELETE /shares/{share_id}": "revoke_share",
}
_KEY = "the candidate's own page, opened by a private address: they agree or refuse there themselves"
_CODE = "a one-time code: only the person types it"
_ID = "identity numbers and documents: the person types them on the page, never through a model"
_OTHER = "the page of a referee or an employer, opened by a private address"
_PUBLIC = "public check of a credential, for machines and for /verify"
_DEV = "developer settings"
_STAFF = "Resana staff only: a person does it"
NO_TOOL = {
    "GET /me": "the page's own start-up call; core.whoami says who the person is",
    "GET /me/request-views": "only the reviewer can access their pinned request filters",
    "POST /me/request-views": "only the reviewer can pin their own request filters",
    "DELETE /me/request-views/{view_id}": "only the reviewer can unpin their own request filters",
    "GET /candidate-invites/{token}": _KEY,
    "POST /candidate-invites/{token}/decline": _KEY,
    "POST /consents": _KEY,
    "POST /consents/declines": _KEY,
    "POST /step-up/challenges": _CODE,
    "POST /step-up/challenges/{challenge_id}/verify": _CODE,
    "POST /checks/{check_id}/otp/confirm": _CODE,
    "POST /identity-checks/{check_id}/otp/confirm": _CODE,
    "POST /checks/{check_id}/inputs": _ID,
    "POST /identity-checks/{check_id}/fallback": _ID,
    "POST /disputes/{dispute_id}/evidence": _ID,
    "POST /uploads": _ID,
    "GET /transliterations": "fills one field of the identity form",
    "GET /reference-invites/{token}": _OTHER,
    "POST /reference-invites/{token}/otp": _OTHER,
    "POST /reference-invites/{token}/otp/verify": _OTHER,
    "PUT /reference-invites/{token}/draft": _OTHER,
    "POST /reference-invites/{token}/responses": _OTHER,
    "POST /reference-invites/{token}/decline": _OTHER,
    "GET /employment-confirmations/{token}": _OTHER,
    "POST /employment-confirmations/{token}/otp": _OTHER,
    "POST /employment-confirmations/{token}/otp/verify": _OTHER,
    "POST /employment-confirmations/{token}": _OTHER,
    "GET /shares/{share_id}/qr": "raw picture: it is shown on the share's page",
    "GET /shares/{share_id}/presentation": _PUBLIC,
    "POST /credentials/verify": _PUBLIC,
    "GET /status-lists/{list_id}": _PUBLIC,
    "GET /issuer": _PUBLIC,
    "GET /webhook-event-types": _DEV,
    "GET /org/webhooks": _DEV,
    "POST /org/webhooks": _DEV,
    "DELETE /org/webhooks/{webhook_id}": _DEV,
    "POST /org/webhooks/{webhook_id}/test": _DEV,
    "GET /ops/tasks": _STAFF,
    "GET /ops/tasks/{task_id}": _STAFF,
    "POST /ops/tasks/{task_id}/claim": _STAFF,
    "POST /ops/tasks/{task_id}/decisions": _STAFF,
    "GET /ops/disputes": _STAFF,
    "POST /ops/disputes/{dispute_id}/decisions": _STAFF,
    "GET /ops/providers": _STAFF,
    "GET /ops/providers/{provider_id}": _STAFF,
    "PATCH /ops/providers/{provider_id}": _STAFF,
    "POST /ops/consent-texts": _STAFF,
    "POST /ops/questionnaires": _STAFF,
    "POST /ops/credentials/revoke-batch": _STAFF,
}
# Scopes that no agent has yet: these tools answer "Missing scope" until the user allows the rows in
# reports/access-changes.md; then set ``agent: true`` in product.yaml and take the scope out here.
WAITING = frozenset({CONSENTS, WALLET_W, ORG})

# Open to Resana's own assistant alone (the owner's yes of 24 December 2026): these scopes, and
# these tools of routes that otherwise answer only a person.
OURS: frozenset[str] = ASSISTANT_SCOPES

# Not part of that yes, or a route that answers only a person: an agent gets the page and what to
# fill in there, until the owner allows it (a row in reports/access-changes.md).
PERSON: frozenset[str] = frozenset(
    {
        "use_credential_for_check",
        "save_check_to_wallet",
        "dispute_check",
        "withdraw_dispute",
    }
)


def document() -> str:
    from tik_api.mcp.tools import CATALOG

    classes = {name: authority.value for name, (authority, _) in CATALOG.items()}
    return table("Tik", ACTIONS, COVERED, NO_TOOL, classes, PERSON, OURS)


if __name__ == "__main__":
    import sys

    sys.stdout.write(document())
