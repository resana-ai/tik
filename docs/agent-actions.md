# What the assistant can do in Tik

Printed by `python -m tik_api.mcp.actions`; do not edit it here. A test compares
it with the routes of the API: a new action without a tool or a reason fails.

- `read` looks. `write` changes only the person's own account or company and can be undone.
- `outward`: another person sees it, or it books or sends. It waits until the person agrees.
- `critical`: the tool does nothing. It answers with the page and what to fill in there.
- `(person)`: the route answers only a person. An agent gets the page, as for `critical`.
- `(own)`: only Resana's own assistant may do it; an outside app cannot.

| Action of the API | Tool | Class | Page |
|---|---|---|---|
| `GET /me` | none: the page's own start-up call; core.whoami says who the person is | | |
| `GET /me/settings` | `get_my_settings` | read | `/settings` |
| `PATCH /me/settings` | `update_my_settings` | write | `/settings` |
| `GET /packages` | `list_verification_packages` | read | |
| `GET /packages/{package_id}` | `get_verification_package` | read | `/packages` |
| `GET /org/packages` | `list_verification_packages` | read | |
| `POST /org/packages` | `create_verification_package` | write | `/packages` |
| `PATCH /org/packages/{package_id}` | `update_verification_package` | write | `/packages` |
| `DELETE /org/packages/{package_id}` | `archive_verification_package` | write | `/packages` |
| `GET /me/request-views` | none: only the reviewer can access their pinned request filters | | |
| `POST /me/request-views` | none: only the reviewer can pin their own request filters | | |
| `DELETE /me/request-views/{view_id}` | none: only the reviewer can unpin their own request filters | | |
| `POST /verification-requests` | `request_verification` | outward | |
| `GET /verification-requests` | `list_verification_requests` | read (own) | `/requests` |
| `GET /verification-requests/{request_id}` | `get_verification_request` | read (own) | `/requests/{request_id}` |
| `GET /verification-requests/{request_id}/report` | `get_verification_report` | read | |
| `GET /verification-requests/{request_id}/report/versions` | `list_report_versions` | read | `/reports/{request_id}` |
| `GET /verification-requests/{request_id}/timeline` | `get_verification_timeline` | read (own) | `/requests/{request_id}` |
| `POST /verification-requests/{request_id}/cancel` | `cancel_verification_request` | outward | `/requests/{request_id}` |
| `POST /verification-requests/{request_id}/remind` | `remind_verification_candidate` | outward | `/requests/{request_id}` |
| `POST /verification-requests/{request_id}/candidate-notices` | `send_candidate_notice` | outward | `/requests/{request_id}` |
| `POST /verification-requests/{request_id}/readers` | `allow_report_reader` | critical | `/requests/{request_id}` |
| `DELETE /verification-requests/{request_id}/readers/{user_id}` | `remove_report_reader` | critical | `/requests/{request_id}` |
| `GET /candidate-invites/{token}` | none: the candidate's own page, opened by a private address: they agree or refuse there themselves | | |
| `POST /candidate-invites/{token}/decline` | none: the candidate's own page, opened by a private address: they agree or refuse there themselves | | |
| `POST /step-up/challenges` | none: a one-time code: only the person types it | | |
| `POST /step-up/challenges/{challenge_id}/verify` | none: a one-time code: only the person types it | | |
| `POST /consents/declines` | none: the candidate's own page, opened by a private address: they agree or refuse there themselves | | |
| `POST /consents` | none: the candidate's own page, opened by a private address: they agree or refuse there themselves | | |
| `DELETE /consents/{consent_id}` | `withdraw_my_consent` | critical | `/me/requests` |
| `GET /consents` | `list_my_consents` | read (own) | `/me/requests` |
| `GET /me/requests` | `list_requests_about_me` | read (own) | `/me/requests` |
| `GET /me/requests/{request_id}/report` | `get_report_about_me` | read (own) | `/me/requests/{request_id}` |
| `POST /checks/{check_id}/inputs` | none: identity numbers and documents: the person types them on the page, never through a model | | |
| `POST /checks/{check_id}/otp/confirm` | none: a one-time code: only the person types it | | |
| `POST /checks/{check_id}/fulfill-with-credential` | `use_credential_for_check` | outward (person) | `/me/requests` |
| `POST /checks/{check_id}/add-to-wallet` | `save_check_to_wallet` | write (person) | `/wallet` |
| `POST /verification-requests/{request_id}/references` | `name_my_referees` | outward (own) | `/me/requests/{request_id}` |
| `GET /verification-requests/{request_id}/references` | `list_my_referees` | read (own) | `/me/requests/{request_id}` |
| `PATCH /references/{reference_id}` | `replace_my_referee` | outward (own) | `/me/requests` |
| `GET /candidate-notices/{notice_id}` | `get_notice` | read (own) | `/me/requests` |
| `POST /candidate-notices/{notice_id}/responses` | `answer_notice` | outward (own) | `/me/requests` |
| `POST /disputes` | `dispute_check` | outward (person) | `/me/requests` |
| `GET /disputes/{dispute_id}` | `get_dispute` | read (own) | `/me/requests` |
| `POST /disputes/{dispute_id}/evidence` | none: identity numbers and documents: the person types them on the page, never through a model | | |
| `DELETE /disputes/{dispute_id}` | `withdraw_dispute` | outward (person) | `/me/requests` |
| `POST /uploads` | none: identity numbers and documents: the person types them on the page, never through a model | | |
| `POST /identity-checks` | `verify_my_identity` | critical (own) | `/wallet/verify/identity` |
| `GET /identity-checks/{check_id}` | `get_identity_check` | read (own) | `/wallet/verify/identity` |
| `POST /identity-checks/{check_id}/otp/confirm` | none: a one-time code: only the person types it | | |
| `POST /identity-checks/{check_id}/fallback` | none: identity numbers and documents: the person types them on the page, never through a model | | |
| `POST /self-checks` | `start_self_check` | critical (own) | `/wallet/verify/{type}` |
| `GET /self-checks/{check_id}` | `get_self_check` | read (own) | `/wallet` |
| `GET /self-checks` | `list_self_checks` | read (own) | `/wallet` |
| `GET /universities` | `search_universities` | read (own) | `/wallet/verify/degree` |
| `GET /transliterations` | none: fills one field of the identity form | | |
| `GET /reference-invites/{token}` | none: the page of a referee or an employer, opened by a private address | | |
| `POST /reference-invites/{token}/otp` | none: the page of a referee or an employer, opened by a private address | | |
| `POST /reference-invites/{token}/otp/verify` | none: the page of a referee or an employer, opened by a private address | | |
| `PUT /reference-invites/{token}/draft` | none: the page of a referee or an employer, opened by a private address | | |
| `POST /reference-invites/{token}/responses` | none: the page of a referee or an employer, opened by a private address | | |
| `POST /reference-invites/{token}/decline` | none: the page of a referee or an employer, opened by a private address | | |
| `GET /employment-confirmations/{token}` | none: the page of a referee or an employer, opened by a private address | | |
| `POST /employment-confirmations/{token}/otp` | none: the page of a referee or an employer, opened by a private address | | |
| `POST /employment-confirmations/{token}/otp/verify` | none: the page of a referee or an employer, opened by a private address | | |
| `POST /employment-confirmations/{token}` | none: the page of a referee or an employer, opened by a private address | | |
| `GET /me/credentials` | `list_my_credentials` | read | |
| `GET /me/credentials/{credential_id}` | `get_credential` | read | `/wallet/credentials/{credential_id}` |
| `PATCH /me/credentials/{credential_id}` | `set_credential_visibility` | outward | `/wallet/credentials/{credential_id}` |
| `DELETE /me/credentials/{credential_id}` | `delete_credential` | critical | `/wallet/credentials/{credential_id}` |
| `GET /me/credentials/{credential_id}/export` | `export_credential` | critical | `/wallet/credentials/{credential_id}` |
| `POST /me/credentials/{credential_id}/renew` | `renew_credential` | critical | `/wallet/credentials/{credential_id}` |
| `GET /me/export` | `export_my_data` | critical | `/settings` |
| `GET /me/profile-state` | `get_profile_verification` | read | `/wallet` |
| `POST /shares` | `share_credential` | outward | |
| `GET /shares` | `list_shares` | read | `/wallet/shares` |
| `GET /shares/{share_id}` | `get_share` | read | `/wallet/shares/{share_id}` |
| `POST /shares/{share_id}/confirm` | `confirm_share` | critical | `/wallet/shares/{share_id}` |
| `DELETE /shares/{share_id}` | `revoke_share` | write | |
| `GET /shares/{share_id}/views` | `list_share_views` | read | `/wallet/shares/{share_id}` |
| `GET /shares/{share_id}/qr` | none: raw picture: it is shown on the share's page | | |
| `GET /shares/{share_id}/presentation` | none: public check of a credential, for machines and for /verify | | |
| `POST /credentials/verify` | none: public check of a credential, for machines and for /verify | | |
| `GET /status-lists/{list_id}` | none: public check of a credential, for machines and for /verify | | |
| `GET /issuer` | none: public check of a credential, for machines and for /verify | | |
| `GET /org/settings` | `get_company_settings` | read | `/settings` |
| `PATCH /org/settings` | `update_company_settings` | critical | `/settings` |
| `GET /org/usage` | `get_verification_usage` | read | `/settings` |
| `GET /org/requests/export` | `export_verification_requests` | critical | `/requests` |
| `GET /webhook-event-types` | none: developer settings | | |
| `GET /org/webhooks` | none: developer settings | | |
| `POST /org/webhooks` | none: developer settings | | |
| `DELETE /org/webhooks/{webhook_id}` | none: developer settings | | |
| `POST /org/webhooks/{webhook_id}/test` | none: developer settings | | |
| `GET /ops/tasks` | none: Resana staff only: a person does it | | |
| `GET /ops/tasks/{task_id}` | none: Resana staff only: a person does it | | |
| `POST /ops/tasks/{task_id}/claim` | none: Resana staff only: a person does it | | |
| `POST /ops/tasks/{task_id}/decisions` | none: Resana staff only: a person does it | | |
| `GET /ops/disputes` | none: Resana staff only: a person does it | | |
| `POST /ops/disputes/{dispute_id}/decisions` | none: Resana staff only: a person does it | | |
| `GET /ops/providers` | none: Resana staff only: a person does it | | |
| `GET /ops/providers/{provider_id}` | none: Resana staff only: a person does it | | |
| `PATCH /ops/providers/{provider_id}` | none: Resana staff only: a person does it | | |
| `POST /ops/consent-texts` | none: Resana staff only: a person does it | | |
| `POST /ops/questionnaires` | none: Resana staff only: a person does it | | |
| `POST /ops/credentials/revoke-batch` | none: Resana staff only: a person does it | | |
