# Tik · Features

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md) · [فارسی](../fa/features.md)

Choose a verification package for one role. Read the candidate notice and identify the requested fields. Check the consent state before following a request through to the report and any dispute.

<p align="center"><img src="../figures/features.svg" alt="First task, feature index and AI assistant" width="496"></p>

| Guide | Before you start |
| --- | --- |
| [Prepare a verification package](features.md#topic-check-packages) | An authorized hiring team member opens Packages in the organization workspace. |
| [Set the team’s verification defaults](features.md#topic-employer-settings) | An organization administrator opens Employer → Settings. Check the organization name and monthly usage before changing the defaults for new requests. |
| [Request checks with consent](features.md#topic-create-request) | A recruiter opens Verification requests → New request in the correct workspace. |
| [Follow a request](features.md#topic-track-request) | The requester opens Verification requests and searches by role or reference. |
| [Read a verification report](features.md#topic-read-report) | A permitted reader selects Open the report on a request with results. |
| [Give time for an explanation](features.md#topic-candidate-notice) | A recruiter opens the notice section of a verification request when a finding needs clarification. |
| [Challenge a finding](features.md#topic-dispute-finding) | A candidate opens Requests for me and selects the employer request with a disputed result. |
| [Withdraw consent](features.md#topic-manage-consent) | The person who granted consent opens Requests for me → Consents. |
| [Choose what a credential shows](features.md#topic-wallet-privacy) | The credential holder opens My wallet and selects a credential. |
| [Share only selected fields](features.md#topic-selective-sharing) | A signed-in holder with a credential opens My wallet → Shares → New share. |
| [Check a presented credential](features.md#topic-verify-credential) | A recipient opens the public Check a credential page or the shared verification link. |
| [Import a file and save a receipt](features.md#topic-credential-file) | A recipient with permission to check a file opens Verify → Check a credential file. |

![Tik](../../images/workspace.png)

Tik records a request, the subject’s consent and the available evidence. A provider must be connected for real checks. A pending result is not a finding.

<a id="topic-check-packages"></a>

## Prepare a verification package

<p align="center"><img src="../figures/guide-check-packages.svg" alt="Prepare a verification package" width="496"></p>

An authorized hiring team member opens Packages in the organization workspace.

### Steps

1. Enter the Persian and English package names.
2. Select the checks for this type of role.
3. If references are included, set the minimum number and whether a manager is required.

### Worked example

Sara needs two references for a shift supervisor, including one former manager. She compares the reference rules in two saved packages.

Select the package only if it requires both two responses and a manager. A count of two alone does not guarantee a manager will answer.

### Check the result

Save the package to reuse it on new requests. Archive an obsolete package so the team can switch to a revised one.

> **Field note**
>
> If requests keep asking for the wrong kind of referee, check the package’s manager requirement and minimum count before reusing it.

### Related API operations and tools

- [`GET /v1/packages`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fpackages)
- [`GET /v1/packages/{package_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fpackages%2F%7Bpackage_id%7D)
- [`tik.list_verification_packages`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.list_verification_packages)
- [`tik.get_verification_package`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.get_verification_package)

[Interactive chapter](../../explore.html?lang=en#guide/check-packages) · [All features](features.md)

<a id="topic-employer-settings"></a>

## Set the team’s verification defaults

<p align="center"><img src="../figures/guide-employer-settings.svg" alt="Set the team’s verification defaults" width="496"></p>

An organization administrator opens Employer → Settings. Check the organization name and monthly usage before changing the defaults for new requests.

### Steps

1. Choose a default package.
2. Select who can open reports and set reference retention between 1 and 12 months.
3. Set the candidate response period to 5–30 working days and the invitation lifetime to 1–7 days.
4. Choose at least one invitation channel.

### Worked example

Cedar Works uses the Engineering package for most requests. An administrator selects Requester and admins for report access and checks the email channel before saving.

Reopen the settings and compare the two deadlines. A seven-day invitation and a seven-working-day response period serve different purposes. No request needs to be sent for this check.

### Check the result

Save and reopen Settings. Check the package on a new request before inviting a candidate. If someone else changed the settings, reload the latest version and review the differences before saving.

> **Field note**
>
> An API update needs the current version in If-Match. Read the settings again before changing who can see reports.

### Related API operations and tools

- [`GET /v1/org/usage`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Forg%2Fusage)
- [`GET /v1/org/settings`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Forg%2Fsettings)
- [`PATCH /v1/org/settings`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=patch+%2Fv1%2Forg%2Fsettings)
- [`tik.get_company_settings`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.get_company_settings)
- [`tik.update_company_settings`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=critical+tik.update_company_settings)

[Interactive chapter](../../explore.html?lang=en#guide/employer-settings) · [All features](features.md)

<a id="topic-create-request"></a>

## Request checks with consent

<p align="center"><img src="../figures/guide-create-request.svg" alt="Request checks with consent" width="496"></p>

A recruiter opens Verification requests → New request in the correct workspace.

### Steps

1. Enter the candidate’s name and a mobile number or email.
2. Add the role, purpose, invitation language and optional recruiting reference.
3. Select a package or individual checks and review before sending.

### Worked example

A logistics team needs employment history for a warehouse lead. Roya selects that check, adds the hiring reference WH-18 and reviews the invitation.

The new request must show WH-18 and the intended check. If consent is pending, leave the check pending while the applicant decides.

### Check the result

The candidate decides separately for each check. Declining one leaves other choices intact. Live checks require a configured source and billing applies when a check starts.

> **Field note**
>
> If a selected check hasn’t started, open that check’s consent status. An answer to another check doesn’t cover it.

### Related API operations and tools

- [`POST /v1/verification-requests`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fverification-requests)
- [`GET /v1/verification-requests/{request_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D)
- [`tik.request_verification`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=outward+tik.request_verification)
- [`tik.get_verification_request`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.get_verification_request)

[Interactive chapter](../../explore.html?lang=en#guide/create-request) · [All features](features.md)

<a id="topic-track-request"></a>

## Follow a request

<p align="center"><img src="../figures/guide-track-request.svg" alt="Follow a request" width="496"></p>

The requester opens Verification requests and searches by role or reference.

### Steps

1. Filter by status and open the matching request.
2. Check the timeline and individual outcomes.
3. Send a reminder only if a response is still needed.

### Worked example

Two teams are hiring a support lead. Neda opens the request for SUP-42 and reads the time of its most recent reminder.

If a reply arrived after the reminder, inspect the remaining check before considering another message. Leave SUP-24 untouched.

### Check the result

Cancelling prevents unstarted checks from running. Checks already underway finish and their charges remain. Test-mode outcomes stay labelled as test data.

> **Field note**
>
> When several roles have the same title, search by recruiting reference and verify the latest timeline before sending a reminder.

### Related API operations and tools

- [`GET /v1/verification-requests/{request_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D)
- [`GET /v1/verification-requests/{request_id}/timeline`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D%2Ftimeline)
- [`tik.list_verification_requests`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.list_verification_requests)
- [`tik.get_verification_timeline`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.get_verification_timeline)

[Interactive chapter](../../explore.html?lang=en#guide/track-request) · [All features](features.md)

<a id="topic-read-report"></a>

## Read a verification report

<p align="center"><img src="../figures/guide-read-report.svg" alt="Read a verification report" width="496"></p>

A permitted reader selects Open the report on a request with results.

### Steps

1. Check whether the report is partial or final.
2. Compare claimed and verified details, read the source and method, and review candidate notes.
3. Use print to save an authorized copy if needed.

### Worked example

Arash has a partial report from Monday. On Wednesday he opens the same request after the second referee has responded.

Compare both report versions. Use the later finding only if the new response appears there, and record any checks still in progress.

### Check the result

When a dispute or response changes the report, check the latest version. Tik presents evidence without an overall candidate score.

> **Field note**
>
> If a printed report differs from the workspace, compare the version and whether the printed copy was partial before using it.

### Related API operations and tools

- [`GET /v1/verification-requests/{request_id}/report`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D%2Freport)
- [`GET /v1/verification-requests/{request_id}/report/versions`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D%2Freport%2Fversions)
- [`tik.get_verification_report`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.get_verification_report)
- [`tik.list_report_versions`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.list_report_versions)

[Interactive chapter](../../explore.html?lang=en#guide/read-report) · [All features](features.md)

<a id="topic-candidate-notice"></a>

## Give time for an explanation

<p align="center"><img src="../figures/guide-candidate-notice.svg" alt="Give time for an explanation" width="496"></p>

A recruiter opens the notice section of a verification request when a finding needs clarification.

### Steps

1. Select the relevant checks, write a specific message and set the response window in days.
2. Send the notice.
3. The candidate can open Requests for me and respond before the displayed deadline.

### Worked example

A report lists Khordad as the final month of employment while the application says Tir. Maryam prepares a notice about this date alone.

The notice should identify the disputed dates. If the candidate explains that Tir was a paid notice period, review the explanation before deciding.

### Check the result

The explanation joins a subsequent report version. Review the response before a human decision.

> **Field note**
>
> If a response seems unrelated, check which findings the notice included and read the candidate’s explanation alongside those findings.

### Related API operations and tools

- [`POST /v1/verification-requests/{request_id}/candidate-notices`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fverification-requests%2F%7Brequest_id%7D%2Fcandidate-notices)
- [`GET /v1/candidate-notices/{notice_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fcandidate-notices%2F%7Bnotice_id%7D)
- [`POST /v1/candidate-notices/{notice_id}/responses`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fcandidate-notices%2F%7Bnotice_id%7D%2Fresponses)
- [`tik.send_candidate_notice`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=outward+tik.send_candidate_notice)
- [`tik.answer_notice`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=outward+tik.answer_notice)

[Interactive chapter](../../explore.html?lang=en#guide/candidate-notice) · [All features](features.md)

<a id="topic-dispute-finding"></a>

## Challenge a finding

<p align="center"><img src="../figures/guide-dispute-finding.svg" alt="Challenge a finding" width="496"></p>

A candidate opens Requests for me and selects the employer request with a disputed result.

### Steps

1. Open your report copy.
2. Select the specific check, explain the discrepancy and attach relevant evidence if available.
3. Submit the dispute.

### Worked example

The history check for a designer omits an eight-month contract. Leila selects that finding and attaches a letter covering those eight months.

Save the dispute number. Open it again and check the employer and dates before adding another document.

### Check the result

A person reviews the evidence. If a correction is accepted, both sides receive an updated report. Check the report version before relying on an earlier copy.

> **Field note**
>
> For a mismatch in employment dates, identify the employer and exact period on the disputed check. Attach evidence for that period only.

### Related API operations and tools

- [`POST /v1/disputes`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fdisputes)
- [`POST /v1/disputes/{dispute_id}/evidence`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fdisputes%2F%7Bdispute_id%7D%2Fevidence)
- [`GET /v1/disputes/{dispute_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fdisputes%2F%7Bdispute_id%7D)
- [`tik.dispute_check`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=outward+tik.dispute_check)
- [`tik.get_dispute`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.get_dispute)

[Interactive chapter](../../explore.html?lang=en#guide/dispute-finding) · [All features](features.md)

<a id="topic-manage-consent"></a>

## Withdraw consent

<p align="center"><img src="../figures/guide-manage-consent.svg" alt="Withdraw consent" width="496"></p>

The person who granted consent opens Requests for me → Consents.

### Steps

1. Identify the request and read the withdrawal notice.
2. Select Revoke and enter the one-time code to confirm.

### Worked example

After withdrawing from the sales role, Omid selects the consent attached to that role and completes the extra confirmation step.

Reopen the consent list. The sales consent should be withdrawn while the separate support application keeps its prior status.

### Check the result

Withdrawal stops running checks, ends related shares and closes the employer’s access. It cannot retrieve copies the recipient has already seen.

> **Field note**
>
> If a request is still accessible after you chose Revoke, check whether you completed the code confirmation for that request.

### Related API operations and tools

- [`POST /v1/step-up/challenges`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fstep-up%2Fchallenges)
- [`POST /v1/step-up/challenges/{challenge_id}/verify`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fstep-up%2Fchallenges%2F%7Bchallenge_id%7D%2Fverify)
- [`DELETE /v1/consents/{consent_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=delete+%2Fv1%2Fconsents%2F%7Bconsent_id%7D)
- [`tik.list_my_consents`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.list_my_consents)
- [`tik.withdraw_my_consent`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=critical+tik.withdraw_my_consent)

[Interactive chapter](../../explore.html?lang=en#guide/manage-consent) · [All features](features.md)

<a id="topic-wallet-privacy"></a>

## Choose what a credential shows

<p align="center"><img src="../figures/guide-wallet-privacy.svg" alt="Choose what a credential shows" width="496"></p>

The credential holder opens My wallet and selects a credential.

### Steps

1. Check the disclosed claims, issue date and expiry.
2. Decide whether to show a tick on your profile.
3. For a personal export, request the file and confirm the one-time code.

### Worked example

Mahsa stores a verified degree in her wallet and keeps her profile verification indicator private while looking at new roles.

Check both views. The degree remains in her wallet. If an employer needs the degree title, Mahsa can choose a separate limited share.

### Check the result

The profile tick signals validity without displaying the underlying fields. An exported SD-JWT file contains sensitive data. Keep it private.

> **Field note**
>
> If someone needs a specific field, showing the profile tick won’t reveal it. Share only the requested field from your wallet.

### Related API operations and tools

- [`GET /v1/me/credentials`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fme%2Fcredentials)
- [`GET /v1/me/profile-state`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fme%2Fprofile-state)
- [`tik.get_credential`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.get_credential)
- [`tik.get_profile_verification`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.get_profile_verification)

[Interactive chapter](../../explore.html?lang=en#guide/wallet-privacy) · [All features](features.md)

<a id="topic-selective-sharing"></a>

## Share only selected fields

<p align="center"><img src="../figures/guide-selective-sharing.svg" alt="Share only selected fields" width="496"></p>

A signed-in holder with a credential opens My wallet → Shares → New share.

### Steps

1. Choose the credential and visible fields.
2. Set a specific Resana organization or anyone with the link as the audience.
3. Set an expiry and confirm the exact selection with the code.

### Worked example

The design studio only needs to know which degree Ava holds. She selects the studio, checks the requested fields and sets a short validity period.

Review the recipient and expiry before confirming. If the recipient is the similarly named agency, cancel the share and select the studio.

### Check the result

The link and QR share the same expiry. Cancel the share to disable both. Create a new share for a different recipient or other details.

> **Field note**
>
> If the chosen organization is wrong, cancel the share and create one for the correct recipient. Reusing the QR code keeps the same audience.

### Related API operations and tools

- [`POST /v1/shares`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fshares)
- [`GET /v1/shares/{share_id}`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fshares%2F%7Bshare_id%7D)
- [`POST /v1/shares/{share_id}/confirm`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fshares%2F%7Bshare_id%7D%2Fconfirm)
- [`tik.share_credential`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=outward+tik.share_credential)
- [`tik.get_share`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=read+tik.get_share)

[Interactive chapter](../../explore.html?lang=en#guide/selective-sharing) · [All features](features.md)

<a id="topic-verify-credential"></a>

## Check a presented credential

<p align="center"><img src="../figures/guide-verify-credential.svg" alt="Check a presented credential" width="496"></p>

A recipient opens the public Check a credential page or the shared verification link.

### Steps

1. Paste a Tik credential or presentation into the checker and select Check.
2. Read the issuer, signature, dates and revocation results separately.

### Worked example

The hiring coordinator receives a presentation for a degree check. The institution appears in the result but the field of study is missing.

Record the verified institution only. If the role requires the field of study, ask the holder for a new presentation that includes it.

### Check the result

Only disclosed fields appear. A sandbox label identifies test data. If validation fails, ask the holder for an updated presentation.

> **Field note**
>
> If a field is missing from an otherwise valid result, ask the holder to include that field in a new presentation.

### Related API operations and tools

- [`POST /v1/credentials/verify`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fcredentials%2Fverify)

[Interactive chapter](../../explore.html?lang=en#guide/verify-credential) · [All features](features.md)

<a id="topic-credential-file"></a>

## Import a file and save a receipt

<p align="center"><img src="../figures/guide-credential-file.svg" alt="Import a file and save a receipt" width="496"></p>

A recipient with permission to check a file opens Verify → Check a credential file.

### Steps

1. Drop a JSON or SD-JWT file up to 60,000 characters into the importer.
2. Review the loaded text and select Check to send it for verification.
3. Download the receipt after the result appears.

### Worked example

Hamed has two exported credential files. He loads the updated one into the verification page and selects Check.

Compare the issuer and result with the file he selected. Download a receipt only after that file has a result.

### Check the result

The receipt records the time, issuer, environment and verification checks. Keep the original credential private and clear the input on a shared device.

> **Field note**
>
> If a file opens but no receipt appears, review the loaded text and select Check. Wait for the result before downloading the receipt.

### Related API operations and tools

- [`GET /v1/me/credentials/{credential_id}/export`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=get+%2Fv1%2Fme%2Fcredentials%2F%7Bcredential_id%7D%2Fexport)
- [`POST /v1/credentials/verify`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=api&item=post+%2Fv1%2Fcredentials%2Fverify)
- [`tik.export_credential`](../../../apps/web/public/reference/index.html?lang=en&product=tik&section=tools&item=critical+tik.export_credential)

[Interactive chapter](../../explore.html?lang=en#guide/credential-file) · [All features](features.md)

[Introduction](index.md) · **Features** · [AI agents](agents.md) · [Interfaces](interfaces.md) · [Deployment](deployment.md)
