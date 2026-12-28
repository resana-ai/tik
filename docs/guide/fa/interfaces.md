# تیک · رابط‌ها

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md) · [English](../en/interfaces.md)

هسته در بررسی پیشنهاد، بسته‌های موجود را کنار داده‌های شفاف نشان می‌دهد. استعلام و رضایت در تیک و با مجوزهای همان محصول نگهداری می‌شود.

<p align="center"><img src="../figures/connections.svg" alt="اتصال و تبادل رویداد" width="496"></p>

برای هر درخواست از نشانی سرویس همان محیط و توکن مختص مخاطب آن استفاده کنید. الگوی مسیر را با شناسهٔ پروندهٔ مجاز پر کنید. روش، پارامترها و پاسخ را در مرجع تعاملی بخوانید.

[مرجع تعاملی](../../../apps/web/public/reference/index.html) · [اتصال‌ها](../../explore.html?lang=fa#connections) · [فیلتر ابزارها](../../explore.html?lang=fa#tools)

## دامنه‌های دسترسی

خط تیره یعنی این ویژگی در شرح عمومی آن دامنه ثبت نشده است. مجوز مؤثر را در نشست جاری بررسی کنید.

| دامنه | کاربرد | دستیار | فقط کارکنان |
| --- | --- | --- | --- |
| `tik.packages:read` | دیدن بسته‌های استعلام و قیمت‌ها | بله | — |
| `tik.requests:read` | دیدن درخواست‌های استعلام | بله | — |
| `tik.requests:write` | درخواست استعلام برای یک کاندید | بله | — |
| `tik.reports:read` | خواندن گزارش‌های استعلام | بله | — |
| `tik.consents:write` | رضایت برای چک‌ها و پس گرفتن آن | — | — |
| `tik.checks:write` | چک‌ها، معرف‌ها و اعتراض‌های خودتان | بله | — |
| `tik.credentials:read` | دیدن کیف مدارک تأییدشده‌ی شما | بله | — |
| `tik.credentials:write` | مدیریت اعتبارنامه‌های کیف شما | — | — |
| `tik.shares:write` | اشتراک و ابطال اشتراک اعتبارنامه‌های شما | بله | — |
| `tik.org:write` | تنظیمات و بسته‌های سازمان شما در تیک | — | — |
| `tik.ops:write` | عملیات تیک (فقط کارکنان رسانا) | — | بله |

## ابزارهای MCP

<p align="center"><img src="../figures/tools.svg" alt="گردش کار و ابزارها" width="496"></p>

ردیف‌ها کلاس هر ابزار را نشان می‌دهند. برای هر تغییر ابتدا سیاست همان ابزار و مراحل تأیید را بخوانید.

| ابزار | نوع | نیاز به فعال‌سازی در مرجع |
| --- | --- | --- |
| `tik.allow_report_reader` | `critical` | خیر |
| `tik.confirm_share` | `critical` | خیر |
| `tik.delete_credential` | `critical` | خیر |
| `tik.export_credential` | `critical` | خیر |
| `tik.export_my_data` | `critical` | خیر |
| `tik.export_verification_requests` | `critical` | خیر |
| `tik.remove_report_reader` | `critical` | خیر |
| `tik.renew_credential` | `critical` | خیر |
| `tik.start_self_check` | `critical` | خیر |
| `tik.update_company_settings` | `critical` | خیر |
| `tik.verify_my_identity` | `critical` | خیر |
| `tik.withdraw_my_consent` | `critical` | خیر |
| `tik.answer_notice` | `outward` | خیر |
| `tik.cancel_verification_request` | `outward` | خیر |
| `tik.dispute_check` | `outward` | خیر |
| `tik.name_my_referees` | `outward` | خیر |
| `tik.remind_verification_candidate` | `outward` | خیر |
| `tik.replace_my_referee` | `outward` | خیر |
| `tik.request_verification` | `outward` | خیر |
| `tik.send_candidate_notice` | `outward` | خیر |
| `tik.set_credential_visibility` | `outward` | خیر |
| `tik.share_credential` | `outward` | خیر |
| `tik.use_credential_for_check` | `outward` | خیر |
| `tik.withdraw_dispute` | `outward` | خیر |
| `tik.get_company_settings` | `read` | خیر |
| `tik.get_credential` | `read` | خیر |
| `tik.get_dispute` | `read` | خیر |
| `tik.get_identity_check` | `read` | خیر |
| `tik.get_my_settings` | `read` | خیر |
| `tik.get_notice` | `read` | خیر |
| `tik.get_profile_verification` | `read` | خیر |
| `tik.get_report_about_me` | `read` | خیر |
| `tik.get_self_check` | `read` | خیر |
| `tik.get_share` | `read` | خیر |
| `tik.get_verification_package` | `read` | خیر |
| `tik.get_verification_report` | `read` | خیر |
| `tik.get_verification_request` | `read` | خیر |
| `tik.get_verification_timeline` | `read` | خیر |
| `tik.get_verification_usage` | `read` | خیر |
| `tik.list_my_consents` | `read` | خیر |
| `tik.list_my_credentials` | `read` | خیر |
| `tik.list_my_referees` | `read` | خیر |
| `tik.list_report_versions` | `read` | خیر |
| `tik.list_requests_about_me` | `read` | خیر |
| `tik.list_self_checks` | `read` | خیر |
| `tik.list_share_views` | `read` | خیر |
| `tik.list_shares` | `read` | خیر |
| `tik.list_verification_packages` | `read` | خیر |
| `tik.list_verification_requests` | `read` | خیر |
| `tik.search_records` | `read` | خیر |
| `tik.search_universities` | `read` | خیر |
| `tik.archive_verification_package` | `write` | خیر |
| `tik.create_verification_package` | `write` | خیر |
| `tik.revoke_share` | `write` | خیر |
| `tik.save_check_to_wallet` | `write` | خیر |
| `tik.update_my_settings` | `write` | خیر |
| `tik.update_verification_package` | `write` | خیر |

## رویدادها

| مسیر | نام‌های ثبت‌شده |
| --- | --- |
| انتشار | `tik.check.completed`, `tik.reference.completed`, `tik.request.status_changed`, `tik.report.ready`, `tik.credential.issued`, `tik.credential.revoked` |
| مصرف | `core.dsr.requested`, `core.consent.revoked`, `core.user.deleted`, `core.org.closed`, `core.member.removed`, `core.product.installed`, `core.product.uninstalled`, `core.message.failed`, `core.file.scanned`, `core.document.parsed`, `core.document.rendered`, `core.entitlement.changed` |
| وب‌هوک | `tik.request.status_changed`, `tik.check.completed`, `tik.reference.completed`, `tik.report.ready` |

پیش از تکرار تحویل، شناسهٔ رویداد و وضعیت مقصد را با هم ببینید. مشخصات یک رویداد به معنای وجود اتصال فعال در محیط شما نیست.

## عملیات HTTP

| روش | مسیر | عنوان در قرارداد |
| --- | --- | --- |
| `GET` | `/.well-known/did.json` | The issuer's did:web document |
| `GET` | `/v1/candidate-invites/{token}` | The organisation, the checks and the consent text of each |
| `POST` | `/v1/candidate-invites/{token}/decline` | Decline the whole request |
| `GET` | `/v1/candidate-notices/{notice_id}` | A notice before a negative decision |
| `POST` | `/v1/candidate-notices/{notice_id}/responses` | Explain: the text joins the next report version |
| `POST` | `/v1/checks/{check_id}/add-to-wallet` | Keep a verified result of an employer's check in my wallet |
| `POST` | `/v1/checks/{check_id}/fulfill-with-credential` | Share a valid wallet credential instead of a new check |
| `POST` | `/v1/checks/{check_id}/inputs` | Details and documents of a check (the consent must be active) |
| `POST` | `/v1/checks/{check_id}/otp/confirm` | Confirm the code sent to the mobile (identity) or the work e-mail (employment) |
| `GET` | `/v1/consents` | My consents |
| `POST` | `/v1/consents` | Consent to the chosen checks of a request (needs a step-up code) |
| `POST` | `/v1/consents/declines` | Decline only the selected checks with a code, without consenting to any checks |
| `DELETE` | `/v1/consents/{consent_id}` | Withdraw a consent: running checks stop, shares end, access is cut |
| `POST` | `/v1/credentials/verify` | Verify a credential or a presentation: signature, expiry and status are reported apart |
| `POST` | `/v1/disputes` | Dispute the result of a check |
| `DELETE` | `/v1/disputes/{dispute_id}` | Withdraw a dispute |
| `GET` | `/v1/disputes/{dispute_id}` | A dispute and its decision |
| `POST` | `/v1/disputes/{dispute_id}/evidence` | Add documents to a dispute |
| `GET` | `/v1/employment-confirmations/{token}` | The one-minute form: confirm or correct title and period |
| `POST` | `/v1/employment-confirmations/{token}` | Confirm, correct, deny or say there is no record |
| `POST` | `/v1/employment-confirmations/{token}/otp` | Send a one-time code to the HR address |
| `POST` | `/v1/employment-confirmations/{token}/otp/verify` | Check the code |
| `POST` | `/v1/identity-checks` | Start my own identity check |
| `GET` | `/v1/identity-checks/{check_id}` | Status and assurance level of an identity check |
| `POST` | `/v1/identity-checks/{check_id}/fallback` | The SIM card is in another name: identity by documents and two people |
| `POST` | `/v1/identity-checks/{check_id}/otp/confirm` | Confirm the code sent to the mobile |
| `GET` | `/v1/issuer` | The issuer's DID and the status lists in use |
| `GET` | `/v1/me` | The calling person, their organisations and their permissions here |
| `GET` | `/v1/me/credentials` | My wallet |
| `DELETE` | `/v1/me/credentials/{credential_id}` | Delete a credential: it is revoked in the status list and its shares end |
| `GET` | `/v1/me/credentials/{credential_id}` | Details: claims, source check and the shares that depend on it |
| `PATCH` | `/v1/me/credentials/{credential_id}` | Show or hide this credential's tick on my Resana profile |
| `GET` | `/v1/me/credentials/{credential_id}/export` | Download the credential for an outside wallet (needs a one-time code) |
| `POST` | `/v1/me/credentials/{credential_id}/renew` | Verify again before it expires |
| `GET` | `/v1/me/export` | Everything Tik holds about me, as JSON |
| `GET` | `/v1/me/profile-state` | Subject and identity level |
| `GET` | `/v1/me/request-views` | My pinned request filters in this organisation |
| `POST` | `/v1/me/request-views` | Pin my current verification request filters |
| `DELETE` | `/v1/me/request-views/{view_id}` | Unpin one of my request views |
| `GET` | `/v1/me/requests` | Requests that reached me, and where they stand |
| `GET` | `/v1/me/requests/{request_id}/report` | My copy of a report: everything but the referees' answers and summary |
| `GET` | `/v1/me/settings` | Personal settings |
| `PATCH` | `/v1/me/settings` | Change personal settings |
| `POST` | `/v1/ops/consent-texts` | Propose a new consent text version (legal review; a second person releases it) |
| `POST` | `/v1/ops/credentials/revoke-batch` | Key incident: revoke every credential signed with a key and issue it again (two people) |
| `GET` | `/v1/ops/disputes` | Disputes and their SLA |
| `POST` | `/v1/ops/disputes/{dispute_id}/decisions` | Decide a dispute (two people) |
| `GET` | `/v1/ops/providers` | Providers: health, latency, cost |
| `GET` | `/v1/ops/providers/{provider_id}` | One provider |
| `PATCH` | `/v1/ops/providers/{provider_id}` | Change a provider's priority or switch it off or on |
| `POST` | `/v1/ops/questionnaires` | Propose a new questionnaire version (a second person releases it) |
| `GET` | `/v1/ops/tasks` | The manual queue |
| `GET` | `/v1/ops/tasks/{task_id}` | One task with only the fields its kind needs |
| `POST` | `/v1/ops/tasks/{task_id}/claim` | Take a task |
| `POST` | `/v1/ops/tasks/{task_id}/decisions` | Record a decision (negative results and identity fallbacks need a second person) |
| `GET` | `/v1/org/packages` | The organisation's packages: the standard ones and its own |
| `POST` | `/v1/org/packages` | Create a custom package |
| `DELETE` | `/v1/org/packages/{package_id}` | Archive a custom package |
| `PATCH` | `/v1/org/packages/{package_id}` | Edit a custom package (If-Match) |
| `GET` | `/v1/org/requests/export` | CSV of requests with external_ref and status (no results) |
| `GET` | `/v1/org/settings` | The organisation's settings |
| `PATCH` | `/v1/org/settings` | Change settings (If-Match) |
| `GET` | `/v1/org/usage` | Checks by type for a Jalali month (YYYY-MM) |
| `GET` | `/v1/org/webhooks` | Webhook subscriptions of the organisation (created in Core) |
| `POST` | `/v1/org/webhooks` | Subscribe a URL to Tik events (HMAC-signed, ids only) |
| `DELETE` | `/v1/org/webhooks/{webhook_id}` | Remove a subscription |
| `POST` | `/v1/org/webhooks/{webhook_id}/test` | Send a test delivery |
| `GET` | `/v1/packages` | Standard packages with price and SLA |
| `GET` | `/v1/packages/{package_id}` | One package with the consent text of each of its checks |
| `GET` | `/v1/reference-invites/{token}` | The questionnaire, who asks and who will read the answers |
| `POST` | `/v1/reference-invites/{token}/decline` | «I do not want to answer»: no consequence for the candidate |
| `PUT` | `/v1/reference-invites/{token}/draft` | Save and continue later |
| `POST` | `/v1/reference-invites/{token}/otp` | Send a one-time code to the contact the candidate gave |
| `POST` | `/v1/reference-invites/{token}/otp/verify` | Check the code |
| `POST` | `/v1/reference-invites/{token}/responses` | Consent and answer |
| `PATCH` | `/v1/references/{reference_id}` | Fix a referee's contact (after a bounce) or replace the referee |
| `GET` | `/v1/self-checks` | My own checks |
| `POST` | `/v1/self-checks` | Start a check of my own (degree, work history, certificate or references) for my wallet |
| `GET` | `/v1/self-checks/{check_id}` | Status of one of my own checks |
| `GET` | `/v1/shares` | My shares, with status and views |
| `POST` | `/v1/shares` | Create a share (needs a one-time code bound to its contents) |
| `DELETE` | `/v1/shares/{share_id}` | Revoke at once: the link answers 410 from now on |
| `GET` | `/v1/shares/{share_id}` | One share |
| `POST` | `/v1/shares/{share_id}/confirm` | Approve a share an agent prepared, with a one-time code bound to it |
| `GET` | `/v1/shares/{share_id}/presentation` | What a verifier sees: the disclosed claims, signed, with their status |
| `GET` | `/v1/shares/{share_id}/qr` | A QR code of the share's link, as SVG |
| `GET` | `/v1/shares/{share_id}/views` | Who looked: time and kind, never an address |
| `GET` | `/v1/status-lists/{list_id}` | A Bitstring Status List (VC, or application/statuslist+jwt) |
| `POST` | `/v1/step-up/challenges` | Send a one-time code bound to an action |
| `POST` | `/v1/step-up/challenges/{challenge_id}/verify` | Check the code; the answer is the proof for the action |
| `GET` | `/v1/transliterations` | The valid Latin spellings of a Persian name |
| `GET` | `/v1/universities` | Universities with their former names and successors |
| `POST` | `/v1/uploads` | Send a card photo or a document to Core files (scanned, encrypted, deleted on a timer) |
| `GET` | `/v1/verification-requests` | The organisation's requests |
| `POST` | `/v1/verification-requests` | Ask for a package of checks for a candidate |
| `GET` | `/v1/verification-requests/{request_id}` | One request: its status and each check, with the partial results already in |
| `POST` | `/v1/verification-requests/{request_id}/cancel` | Cancel a request (running checks finish, the rest stops) |
| `POST` | `/v1/verification-requests/{request_id}/candidate-notices` | Tell the candidate before a negative decision and give time to explain |
| `POST` | `/v1/verification-requests/{request_id}/readers` | Let a team member read this candidate's report (tik_report_reader) |
| `DELETE` | `/v1/verification-requests/{request_id}/readers/{user_id}` | Withdraw a team member's access to this report |
| `GET` | `/v1/verification-requests/{request_id}/references` | My referees and where each stands (never their answers) |
| `POST` | `/v1/verification-requests/{request_id}/references` | Add 2 to 5 referees |
| `POST` | `/v1/verification-requests/{request_id}/remind` | Remind the candidate (once per 24 hours) |
| `GET` | `/v1/verification-requests/{request_id}/report` | The report (JSON, or PDF with Accept: application/pdf) |
| `GET` | `/v1/verification-requests/{request_id}/report/versions` | Report versions and why each exists |
| `GET` | `/v1/verification-requests/{request_id}/timeline` | What happened, without personal data |
| `GET` | `/v1/webhook-event-types` | Events an organisation can receive (ids only; personal wallet events never go to organisations) |

[معرفی](index.md) · [امکانات](features.md) · [دستیار و عامل‌ها](agents.md) · **رابط‌ها** · [راه‌اندازی](deployment.md)
