"""The verification requests are searched, filtered, sorted and counted over the whole stock, not over one page:
a record behind 130 others is found in every spelling, by its own organisation only."""

from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from httpx import AsyncClient

from tests.integration.test_mcp import mcp, mint, signing_keys  # noqa: F401 - fixtures
from tik_api import clock, security
from tik_api.db import system_session
from tik_api.models.core import Check, VerificationRequest

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
OLD = datetime(2026, 1, 1, tzinfo=UTC)
# one record, typed as people type: half-space or none, Arabic letters, Persian digits, a part of a word
SPELLINGS = (
    "نرم‌افزار",
    "نرم افزار",
    "نرمافزار",
    "ارشد نرم",
    "react",
    "REACT 12",
    "ری‌اکت ۱۲",
    "كارشناس",
    "افزا",
    "رے‌اکت ١٢",
    "ک\u0670ار\u06d6شناس",
    "cv ۴۲",
)
TITLE = "کارشناس ارشد نرم‌افزار React ری‌اکت ۱۲ ＣＶ４２"


async def every_page(client: AsyncClient, path: str, **params: Any) -> list[dict[str, Any]]:
    """All rows by following the cursor; every page but the last is full."""
    rows: list[dict[str, Any]] = []
    cursor = None
    while True:
        query = {**params, "limit": 50} | ({"cursor": cursor} if cursor else {})
        response = await client.get(path, params=query)
        assert response.status_code == 200, response.text
        page = response.json()
        rows += page["items"]
        cursor = page["next_cursor"]
        if cursor is None:
            assert page["total"] == len(rows) == len({r["id"] for r in rows})
            return rows
        assert len(page["items"]) == 50


async def refused(client: AsyncClient, path: str) -> None:
    """Odd input is an empty result or a clear refusal, never a fault of the server."""
    for q in ("%", "_", "\\", "'; --", "\x00", "\u200c", "((", "😀", " "):
        assert (await client.get(path, params={"q": q})).status_code in (200, 400, 422), q
    for cursor in ("x", "W10", "WyJhIiwxLCJiIl0", "٣"):
        assert (await client.get(path, params={"cursor": cursor})).status_code == 400, cursor


@pytest.fixture
async def stock(app: Any) -> None:
    states = ("awaiting_consent", "in_progress", "report_ready", "delivered")
    async with system_session(app.state.sessionmaker) as session:
        for n in range(131):
            session.add(
                VerificationRequest(
                    id=f"vrq_{n:03d}",
                    tenant_id="org_test",
                    requested_by="usr_admin" if n else "usr_somebody",
                    purpose="employment",
                    role_title=TITLE if n == 0 else "فروشنده",
                    candidate_name="آرش رضایی" if n == 0 else f"داوطلب {n:03d}",
                    external_ref=f"REF-{n:03d}",
                    status=states[n % 4],
                    due_at=clock.now() + timedelta(days=n - 65) if n % 5 else None,
                    created_at=OLD + timedelta(hours=n),
                )
            )
        session.add(
            VerificationRequest(
                id="vrq_foreign", tenant_id="org_other", requested_by="u", purpose="employment", role_title=TITLE
            )
        )
        await session.flush()
        for n in range(131):
            for k in range(n % 3 + 1):
                state = "completed" if k == 0 else "pending_consent"
                session.add(
                    Check(
                        id=f"chk_{n}_{k}",
                        tenant_id="org_test",
                        request_id=f"vrq_{n:03d}",
                        type="identity",
                        status=state,
                    )
                )


async def test_the_oldest_request_is_found_in_every_spelling(client: AsyncClient, stock: None) -> None:
    path = "/v1/verification-requests"
    for q in (*SPELLINGS, "ارش", "آرش رضايي", "ref-000", "ref-۰۰۰"):
        found = (await client.get(path, params={"q": q})).json()
        assert [r["id"] for r in found["items"]] == ["vrq_000"] and found["total"] == 1, q
    await refused(client, path)


async def test_filters_order_and_counts_cover_the_whole_stock(client: AsyncClient, stock: None, as_user: Any) -> None:
    path = "/v1/verification-requests"
    page = (await client.get(path, params={"status": "delivered", "limit": 5})).json()
    assert page["by_status"] == {"awaiting_consent": 33, "in_progress": 33, "report_ready": 33, "delivered": 32}
    assert page["total"] == 32 and {r["status"] for r in page["items"]} == {"delivered"}
    late = await every_page(client, path, overdue="true", sort="due")
    assert late and all(r["overdue"] for r in late)
    rest = await every_page(client, path, overdue="false")
    assert len(late) + len(rest) == 131 and not any(r["overdue"] for r in rest)
    due = [r["due_at"] for r in late]
    assert due == sorted(due)
    most = await every_page(client, path, sort="-left")
    left = [r["total_checks"] - r["completed_checks"] for r in most]
    assert left == sorted(left, reverse=True)


async def test_the_search_over_all_products_finds_what_this_person_may_open(
    client: AsyncClient,
    stock: None,
    mcp: Any,  # noqa: F811
    app: Any,
) -> None:
    dep = security.current_principal
    app.dependency_overrides.pop(dep)  # every call with its own token, as in life

    async def search(q: str, sub: str = "usr_admin", org: str = "org_test", **more: Any) -> Any:
        scopes = more.pop("scopes", ["tik.requests:read"])
        token = mint(sub, scopes, org=org, agent="resana.search", outside=more.pop("outside", False))
        failed, found = await mcp("search_records", {"q": q, **more}, token, org)
        assert not failed, found
        return found

    nothing = {"total": 0, "items": []}
    for q in (*SPELLINGS, "آرش رضايي", "ref-۰۰۰", "آرش react"):
        found = await search(q)
        assert [i["id"] for i in found["items"]] == ["vrq_000"] and found["total"] == 1, q
    item = found["items"][0]
    assert item["title"] == "آرش رضایی" and TITLE in item["note"] and item["url"].endswith("/requests/vrq_000")
    assert set(item) == {"id", "kind", "title", "note", "url"} and "ready" not in str(item)
    many = await search("فروشنده", limit=5)
    assert many["total"] == 130 and many["items"][0]["id"] == "vrq_130"
    assert await search("آرش قناری") == nothing and await search("\u200c\u200c") == nothing
    assert await search("react", scopes=["tik.packages:read"]) == nothing
    assert await search("react", outside=True) == nothing  # only Resana's own assistant holds this scope
    assert await search("react", sub="usr_stranger") == nothing  # no role in the company (any more)
    assert await search("react", org="org_unknown") == nothing
