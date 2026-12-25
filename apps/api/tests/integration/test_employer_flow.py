"""An employer's whole package: identity, work history (work e-mail and an HR form), references with
redaction and a cited summary, the report and the candidate's copy."""

from datetime import timedelta

import pytest
from httpx import AsyncClient

from tests.integration.conftest import NATIONAL_ID, invite_token, ok, step_up
from tests.integration.worker import build, drain
from tik_api import clock
from tik_api.platform.fake import DEV_OTP_CODE, FakePlatform

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def consent_all(client: AsyncClient, platform: FakePlatform, as_user) -> dict:  # type: ignore[no-untyped-def,type-arg]
    token = invite_token(platform)
    as_user("usr_leila")
    invite = await ok(await client.get(f"/v1/candidate-invites/{token}"))
    ids = [c["id"] for c in invite["checks"]]
    proof = await step_up(client, {"purpose": "consent", "invite_token": token, "check_ids": ids})
    await ok(
        await client.post(
            "/v1/consents", json={"invite_token": token, "check_ids": ids, "device_id": "dev-leila"}, headers=proof
        ),
        201,
    )
    return {c["type"] + str(i): c["id"] for i, c in enumerate(invite["checks"])} | {
        "all": ids,
        "by_type": {c["type"]: [x["id"] for x in invite["checks"] if x["type"] == c["type"]] for c in invite["checks"]},
    }


async def test_identity_check_of_an_employer_request_then_report(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD002")
    ids = await consent_all(client, platform, as_user)
    check_id = ids["by_type"]["identity"][0]
    inputs = await ok(
        await client.post(
            f"/v1/checks/{check_id}/inputs", json={"identity": {"national_id": NATIONAL_ID, "mobile": "09121234567"}}
        )
    )
    assert inputs["next"] == "otp"
    await ok(
        await client.post(
            f"/v1/checks/{check_id}/otp/confirm",
            json={"challenge_id": inputs["challenge"]["challenge_id"], "code": DEV_OTP_CODE},
        )
    )
    runner, _, _ = build(app)
    await drain(runner)
    as_user("usr_recruiter")
    detail = await ok(await client.get(f"/v1/verification-requests/{created['id']}"))
    assert detail["status"] == "report_ready"
    assert detail["checks"][0]["result"] == "verified" and detail["checks"][0]["assurance_level"] == "source_verified"
    assert (
        platform.usage and platform.usage[0]["unit"] == "check.identity"
    )  # metered when the check started, and only then
    delivered = await client.get(f"/v1/verification-requests/{created['id']}/report")
    assert delivered.headers["Cache-Control"] == "private, no-store"
    report = await ok(delivered)
    section = report["sections"][0]
    assert section["source"] and section["method"] and section["completed_at"]
    assert (
        section["result"] == "verified"
        and section["environment"] == "sandbox"
        and report["watermark"]["viewer"] == "usr_recruiter"
    )
    assert "national_id" not in str(report).lower().replace("national_id_verified", "") and NATIONAL_ID not in str(
        report
    )
    assert report["subject"]["display_name_fa"] == "لیلا رضایی" and report["subject"]["source"] == "verified_identity"
    after = await ok(await client.get(f"/v1/verification-requests/{created['id']}"))
    assert after["status"] == "delivered"  # opening the final report delivers it
    pdf = await client.get(f"/v1/verification-requests/{created['id']}/report", headers={"Accept": "application/pdf"})
    assert (
        pdf.status_code == 200 and pdf.headers["content-type"] == "application/pdf" and b"Tik" in pdf.content
    ) or b"<html" in pdf.content
    versions = await ok(await client.get(f"/v1/verification-requests/{created['id']}/report/versions"))
    assert [v["reason"] for v in versions["items"]] == ["initial"]


async def test_viewer_sees_status_only_and_a_stranger_sees_nothing(
    client: AsyncClient, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD002")
    as_user("usr_viewer")
    detail = await ok(await client.get(f"/v1/verification-requests/{created['id']}"))
    assert all(c["result"] is None for c in detail["checks"])
    assert (await client.get(f"/v1/verification-requests/{created['id']}/report")).status_code in {403, 409}
    as_user("usr_other")
    assert (
        await client.get(f"/v1/verification-requests/{created['id']}", headers={"X-Resana-Org": "org_other"})
    ).status_code == 404  # RLS: not their tenant
    as_user("usr_manager")
    assert (
        await client.get(f"/v1/verification-requests/{created['id']}")
    ).status_code == 404  # a hiring manager sees only their own candidates


async def test_work_email_needs_a_company_domain_and_a_person_confirms_it(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    await make_request("pkg_01J9STD001")
    ids = await consent_all(client, platform, as_user)
    job = ids["by_type"]["employment"][0]
    base = {
        "employer": "دیجی‌نو",
        "title": "مدیر ریسک",
        "period_from": "1399-07",
        "current": True,
        "method": "work_email",
        "work_email": "leila@digino.example",
    }
    public = await client.post(
        f"/v1/checks/{job}/inputs", json={"employment": {**base, "work_email": "leila@gmail.com"}}
    )
    assert public.status_code == 422 and public.json()["code"] == "work_email_domain"  # a public domain proves nothing
    sent = await ok(await client.post(f"/v1/checks/{job}/inputs", json={"employment": base}))
    assert sent["next"] == "work_email_otp"
    assert platform.otps[sent["challenge"]["challenge_id"]]["destination"] == "leila@digino.example"
    confirmed = await ok(
        await client.post(
            f"/v1/checks/{job}/otp/confirm",
            json={"challenge_id": sent["challenge"]["challenge_id"], "code": DEV_OTP_CODE},
        )
    )
    assert confirmed["next"] == "manual_review"  # the domain is not yet known to belong to the company
    as_user("usr_ops", scopes=frozenset({"tik.ops:write"}))
    tasks = (await ok(await client.get("/v1/ops/tasks", params={"kind": "domain_confirmation"})))["items"]
    assert (
        tasks[0]["context"]["domain"] == "digino.example" and "work_email" not in tasks[0]["claims"]
    )  # staff see only what they need
    done = await ok(
        await client.post(
            f"/v1/ops/tasks/{tasks[0]['id']}/decisions",
            json={
                "decision": {"outcome": "verified", "domain": "digino.example"},
                "reason": "domain belongs to the company website",
            },
        )
    )
    assert done["status"] == "done"
    as_user("usr_leila")
    checks = (await ok(await client.get("/v1/me/requests")))["items"][0]["checks"]
    employment = next(c for c in checks if c["id"] == job)
    assert (
        employment["status"] == "completed"
        and employment["result"] == "verified"
        and employment["assurance_level"] == "source_verified"
    )


async def test_hr_form_only_goes_to_an_independent_contact(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD001")
    ids = await consent_all(client, platform, as_user)
    job = ids["by_type"]["employment"][1]
    body = {
        "employer": "شرکت قدیمی",
        "title": "مدیر ریسک",
        "period_from": "1399-07",
        "period_to": "1403-12",
        "method": "employer_confirmation",
        "hr_contact": "hr@qadimi.example",
    }
    sent = await ok(await client.post(f"/v1/checks/{job}/inputs", json={"employment": body}))
    assert sent["next"] == "manual_review"  # a contact only the candidate supplied is not independent
    assert not [m for m in platform.messages if m["to"] == "hr@qadimi.example"]
    as_user("usr_ops", scopes=frozenset({"tik.ops:write"}))
    task = (await ok(await client.get("/v1/ops/tasks", params={"kind": "hr_contact_discovery"})))["items"][0]
    assert task["context"]["candidate_supplied_contact"] is True
    await ok(
        await client.post(
            f"/v1/ops/tasks/{task['id']}/decisions",
            json={"decision": {"contact": "hr@qadimi-official.example"}, "reason": "found on the company's own site"},
        )
    )
    form_link = next(m["body"] for m in platform.messages if m["to"] == "hr@qadimi-official.example")
    token = form_link.split("/e/")[1].split()[0]
    form = await ok(await client.get(f"/v1/employment-confirmations/{token}"))
    assert form["asked"] == ["title", "period", "employment_type"] and form["claimed"]["title"] == "مدیر ریسک"
    assert "performance" not in str(form).lower() and "salary" not in str(form).lower()
    challenge = await ok(await client.post(f"/v1/employment-confirmations/{token}/otp"), 201)
    proof = (
        await ok(
            await client.post(
                f"/v1/employment-confirmations/{token}/otp/verify",
                json={"challenge_id": challenge["challenge_id"], "code": DEV_OTP_CODE},
            )
        )
    )["step_up_token"]
    missing = await client.post(
        f"/v1/employment-confirmations/{token}",
        json={"response": "corrected", "title": "کارشناس ارشد ریسک", "period": "1399-07..1403-12"},
    )
    assert missing.status_code == 401
    await ok(
        await client.post(
            f"/v1/employment-confirmations/{token}",
            json={"response": "corrected", "title": "کارشناس ارشد ریسک", "period": "1399-07..1403-12"},
            headers={"X-Step-Up-Token": proof},
        ),
        201,
    )
    assert (await client.get(f"/v1/employment-confirmations/{token}")).status_code == 410  # a link works once
    as_user("usr_recruiter")
    detail = await ok(await client.get(f"/v1/verification-requests/{created['id']}"))
    hr = next(c for c in detail["checks"] if c["id"] == job)
    assert hr["result"] == "discrepancy" and hr["assurance_level"] == "source_verified"
    assert (
        "ادعا: مدیر ریسک" in hr["explanation"]["fa"] and "تأییدشده: کارشناس ارشد ریسک" in hr["explanation"]["fa"]
    )  # claim and verified side by side, no judgement


async def test_references_redaction_citations_and_the_candidate_copy(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD004")  # references only
    await consent_all(client, platform, as_user)
    few = await client.post(
        f"/v1/verification-requests/{created['id']}/references",
        json={"referees": [{"name": "علی مدیر", "relationship": "manager", "contact": "09350000001"}]},
    )
    assert few.status_code == 422 and few.json()["code"] == "reference_limit"
    own = await client.post(
        f"/v1/verification-requests/{created['id']}/references",
        json={
            "referees": [
                {"name": "خودم", "relationship": "peer", "contact": "09121234567"},
                {"name": "ب", "relationship": "peer", "contact": "09350000002"},
            ]
        },
    )
    assert own.status_code == 422 and own.json()["code"] == "referee_is_candidate"
    nobody_manager = await client.post(
        f"/v1/verification-requests/{created['id']}/references",
        json={
            "referees": [
                {"name": "الف الف", "relationship": "peer", "contact": "09350000001"},
                {"name": "ب ب", "relationship": "client", "contact": "09350000002"},
            ]
        },
    )
    assert nobody_manager.status_code == 200 or nobody_manager.status_code == 201
    await ok(
        await client.post(
            f"/v1/verification-requests/{created['id']}/references",
            json={"referees": [{"name": "ج ج", "relationship": "manager", "contact": "ref3@example.test"}]},
        ),
        201,
    )
    tokens = [m["body"].split("/r/")[1].split()[0] for m in platform.messages if "/r/" in m["body"]]
    assert len(tokens) == 3
    assert all(
        "نام" not in m["body"].split("/r/")[0][-40:]
        for m in platform.messages
        if "/r/" in m["body"] and m["channel"] == "sms"
    )  # an SMS carries no name

    def answers_for(questions: list[dict], text: str) -> dict:  # type: ignore[type-arg]
        filled: dict = {}  # type: ignore[type-arg]
        for q in questions:
            filled[q["id"]] = {"scale": 4, "choice": "yes", "text": "یک سال همکاری"}[q["kind"]]
        filled.update({"strength": text, "growth": "مستندسازی"})
        return filled

    texts = [
        "پروژه‌ی پرداخت را زودتر از موعد تحویل داد. می‌دانم که حامله بود و مرخصی زایمان رفت.",
        "طراحی سرویس‌ها را به‌خوبی انجام داد و تیم را آموزش داد.",
        "همیشه به تعهداتش عمل می‌کرد و بازخورد را می‌پذیرفت.",
    ]
    as_user("usr_nima")  # referees have no account: the routes need only the link and the code
    for index, token in enumerate(tokens):
        page = await ok(await client.get(f"/v1/reference-invites/{token}", headers={"X-Resana-Org": ""}))
        assert (
            page["candidate_name"] == "لیلا رضایی"
            and page["organization"] == "شرکت آزمایشی"
            and "فقط برای سازمان" in page["consent"]["body"]
        )
        ch = await ok(await client.post(f"/v1/reference-invites/{token}/otp"), 201)
        proof = (
            await ok(
                await client.post(
                    f"/v1/reference-invites/{token}/otp/verify",
                    json={"challenge_id": ch["challenge_id"], "code": DEV_OTP_CODE},
                )
            )
        )["step_up_token"]
        clock.travel(timedelta(minutes=4))  # a real person takes minutes; under a minute is flagged
        submitted = await client.post(
            f"/v1/reference-invites/{token}/responses",
            json={
                "answers": answers_for(page["questionnaire"]["questions"], texts[index]),
                "consent": True,
                "device_id": f"dev-ref-{index}",
            },
            headers={"X-Step-Up-Token": proof},
        )
        assert submitted.status_code == 201
    as_user("usr_leila")
    mine = await ok(await client.get(f"/v1/verification-requests/{created['id']}/references"))
    assert mine["completed_count"] == 3 and "answers" not in str(mine)  # the candidate sees completion only
    # the worker: redaction on top of the rules, fraud signals (all three were too fast) and a cited summary
    _runner, loop, core = build(app)
    core.outputs["prompts/tik/summarize-references"] = {"points": []}
    ref_ids = [r["id"] for r in mine["items"]]
    core.outputs["prompts/tik/summarize-references"] = {
        "points": [
            {
                "text": "یک معرف می‌گوید پروژه‌ی پرداخت زودتر از موعد تحویل شد.",
                "citations": [{"referee": ref_ids[0], "question": "strength"}],
            },
            {
                "text": "او بهترین کاندید است و استخدام کنید.",
                "citations": [{"referee": ref_ids[1], "question": "strength"}],
            },
            {
                "text": "یک معرف ادعای نادرست دارد.",
                "citations": [{"referee": "ref_nonexistent", "question": "strength"}],
            },
        ]
    }
    assert await loop.run_once() >= 3
    as_user("usr_recruiter")
    detail = await ok(await client.get(f"/v1/verification-requests/{created['id']}"))
    assert detail["status"] in {"report_ready", "in_progress"}
    report = await ok(await client.get(f"/v1/verification-requests/{created['id']}/report"))
    ref = next(s for s in report["sections"] if s["type"] == "reference")
    shown = str(ref["referees"])
    assert (
        "حامله" not in shown and "زایمان" not in shown and "مستندسازی" in shown
    )  # sensitive mention removed, the rest kept
    assert ref["completed_count"] == 3 and ref["total_count"] == 3 and ref["result"] == "verified"
    assert (
        report["summary"] and len(report["summary"]["points"]) == 1
    )  # the ranking and the invented citation were dropped
    assert report["summary"]["points"][0]["citations"][0]["question"] == "strength"
    versions = await ok(await client.get(f"/v1/verification-requests/{created['id']}/report/versions"))
    assert [v["reason"] for v in versions["items"]] == ["initial", "summary_added"]
    as_user("usr_leila")
    mine_report = await ok(await client.get(f"/v1/me/requests/{created['id']}/report"))
    candidate_ref = next(s for s in mine_report["sections"] if s["type"] == "reference")
    assert (
        "referees" not in candidate_ref and mine_report["summary"] is None
    )  # no answers, no summary for the candidate
    assert (await ok(await client.get("/v1/me/credentials")))[
        "items"
    ] == []  # an employer's result enters the wallet only if the person chooses


async def test_no_model_means_redacted_answers_and_a_label_not_a_summary(
    client: AsyncClient, app, platform: FakePlatform, make_request, as_user
) -> None:  # type: ignore[no-untyped-def]
    created = await make_request("pkg_01J9STD004")
    await consent_all(client, platform, as_user)
    await ok(
        await client.post(
            f"/v1/verification-requests/{created['id']}/references",
            json={
                "referees": [
                    {"name": "الف الف", "relationship": "manager", "contact": "09350000001"},
                    {"name": "ب ب", "relationship": "peer", "contact": "09350000002"},
                    {"name": "ج ج", "relationship": "peer", "contact": "09350000003"},
                ]
            },
        ),
        201,
    )
    tokens = [m["body"].split("/r/")[1].split()[0] for m in platform.messages if "/r/" in m["body"]]
    for token in tokens:
        page = await ok(await client.get(f"/v1/reference-invites/{token}"))
        answers = {
            q["id"]: {"scale": 4, "choice": "yes", "text": "یک سال"}[q["kind"]]
            for q in page["questionnaire"]["questions"]
        }
        answers["strength"] = "او متأهل است و کارش خوب بود."
        ch = await ok(await client.post(f"/v1/reference-invites/{token}/otp"), 201)
        proof = (
            await ok(
                await client.post(
                    f"/v1/reference-invites/{token}/otp/verify",
                    json={"challenge_id": ch["challenge_id"], "code": DEV_OTP_CODE},
                )
            )
        )["step_up_token"]
        await ok(
            await client.post(
                f"/v1/reference-invites/{token}/responses",
                json={"answers": answers, "consent": True},
                headers={"X-Step-Up-Token": proof},
            ),
            201,
        )
    _, loop, _ = build(app)  # a worker whose AI answers nothing, like the live stack without a model key
    await loop.run_once()
    as_user("usr_recruiter")
    report = await ok(await client.get(f"/v1/verification-requests/{created['id']}/report"))
    ref = next(s for s in report["sections"] if s["type"] == "reference")
    assert "متأهل" not in str(ref["referees"]) and ref["referees"][0]["answers"]
    assert report["summary"]["status"] == "not_ready" and report["summary"]["note"]["fa"] == "خلاصه هنوز آماده نیست"
