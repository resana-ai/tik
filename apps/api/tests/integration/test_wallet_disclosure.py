"""Wallet projections from synthetic completed checks. Only approved fields leave the check."""

from datetime import UTC, datetime, timedelta

import pytest

from tests.integration.conftest import ok
from tests.integration.test_employer_flow import consent_all
from tik_api import clock
from tik_api.db import system_session
from tik_api.models.core import Check, Subject
from tik_api.models.people import ReferenceSummary
from tik_api.services import checks, wallet
from tik_api.settings import get_settings

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_wallet_pages_count_visible_cards_before_slicing(client, app, platform, make_request, as_user):
    clock.freeze(clock.now())
    await make_request()
    ids = await consent_all(client, platform, as_user)
    async with system_session(app.state.sessionmaker) as db:
        first = await db.get(Check, ids["all"][0])
        assert first and first.subject_id
        subject = await db.get(Subject, first.subject_id)
        assert subject
        for status in ("expired", "active", "suspended", "revoked", "expired"):
            clock.travel(timedelta(minutes=1))
            card = await wallet.mint(
                db,
                get_settings(),
                subject=subject,
                ctype="certificate",
                claims={"name": "Design"},
                title="Design",
                expires=None if status == "active" else clock.now() + timedelta(minutes=1),
                assurance="source_verified",
                environment="sandbox",
                method=None,
                source=None,
                verified_at=None,
                source_check_id=None,
            )
            if status in {"suspended", "revoked"}:
                card.status = status
    clock.travel(timedelta(minutes=1))
    path = "/v1/me/credentials"
    page = await ok(await client.get(path, params={"type": "certificate", "limit": 1}))
    assert [item["status"] for item in page["items"]] == ["suspended"]
    assert page["next_cursor"]
    last = await ok(await client.get(path, params={"type": "certificate", "limit": 1, "cursor": page["next_cursor"]}))
    assert [item["status"] for item in last["items"]] == ["active"]
    assert last["next_cursor"] is None
    history = await ok(await client.get(path, params={"include_expired": True}))
    assert [item["status"] for item in history["items"]] == ["expired", "revoked", "suspended", "active", "expired"]


@pytest.mark.parametrize(
    ("kind", "data", "expected"),
    [
        (
            "degree",
            {"institution": "Central College", "field": "Computing", "degree": "MSc", "graduation_year": "2020"},
            {"institution": "Central College", "field": "Computing", "degree": "MSc", "graduation_year": "2020"},
        ),
        (
            "employment",
            {"employer": "Studio North", "title": "Engineer", "period": "2017..2020"},
            {
                "employer": "Studio North",
                "title": "Engineer",
                "period_from": "2017",
                "period_to": "2020",
                "employment_type": "employee",
                "current": False,
            },
        ),
        (
            "employment",
            {"employer": "Studio North", "title": "Analyst", "current": "true", "period": "2021..2022"},
            {
                "employer": "Studio North",
                "title": "Analyst",
                "period_from": "2021",
                "employment_type": "employee",
                "current": True,
            },
        ),
        (
            "employment",
            {"employer": "Studio North", "title": "Analyst", "period": "2023"},
            {
                "employer": "Studio North",
                "title": "Analyst",
                "period_from": "2023",
                "employment_type": "employee",
                "current": False,
            },
        ),
        (
            "certificate",
            {"name": "Service design", "issuer": "Service board", "expires_on": "2028-03-01"},
            {"name": "Service design", "issuer": "Service board", "expires_on": "2028-03-01"},
        ),
        ("reference", {}, {"points": ["Confirmed delivery"], "completed_count": 2, "total_count": 3}),
    ],
)
async def test_wallet_keeps_only_allowed_fields_and_permitted_reference_points(
    client, app, platform, make_request, as_user, kind, data, expected
):
    clock.freeze(clock.now() + timedelta(minutes=1))
    await make_request()
    ids = await consent_all(client, platform, as_user)
    async with system_session(app.state.sessionmaker) as db:
        first = await db.get(Check, ids["all"][0])
        assert first and first.subject_id
        subject = await db.get(Subject, first.subject_id)
        assert subject
        check = Check(
            id="chk_followup",
            type=kind,
            request_id=first.request_id,
            subject_id=subject.id,
            tenant_id=first.tenant_id,
            environment="sandbox",
        )
        db.add(check)
        await db.flush()
        assert await wallet.issue_from_check(db, check) is None
        check.status, check.result = "completed", "verified"
        check.completed_at = clock.now()
        if kind == "certificate":
            expiry = (clock.now() + timedelta(days=60)).date().isoformat()
            data = {**data, "expires_on": expiry}
            expected = {**expected, "expires_on": expiry}
        await checks.put_claim(db, check, "private_phone", verified="not shared")
        assert await wallet.build_claims(db, check, subject) is None
        assert await wallet.issue_from_check(db, check) is None
        for key, value in data.items():
            await checks.put_claim(db, check, key, claimed="old entry", verified=value)
        if kind == "reference":
            summary = ReferenceSummary(
                id="sum_followup",
                tenant_id=check.tenant_id,
                check_id=check.id,
                request_id=check.request_id,
                status="ready",
                generated_by="rules",
                completed_count=2,
                total_count=3,
                points=[{"text": "Internal only", "shareable": False}],
            )
            db.add(summary)
            await db.flush()
            assert await wallet.build_claims(db, check, subject) is None
            summary.points = [*summary.points, {"text": "Confirmed delivery", "shareable": True}]
            await db.flush()
        result = await wallet.build_claims(db, check, subject)
        assert result and result[1] == expected
        card = await wallet.issue_from_check(db, check)
        assert card and await wallet.issue_from_check(db, check) is card
        assert "claims" not in wallet.view(card)
        assert wallet.view(card, include_claims=True)["claims"] == expected
        if kind == "certificate":
            assert result[3] == datetime.fromisoformat(data["expires_on"]).replace(tzinfo=UTC)
            assert card.expires_at and card.expires_at <= result[3]
        if card.expires_at:
            clock.travel(card.expires_at - clock.now() + timedelta(seconds=1))
            assert wallet.view(card)["status"] == "expired"
