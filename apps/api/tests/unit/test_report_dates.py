from datetime import UTC, datetime

import pytest

from tik_api.domain.report_html import render


@pytest.mark.parametrize(
    ("language", "before", "after"),
    [("fa", "۱۴۰۵/۰۶/۳۱", "۱۴۰۵/۰۷/۰۱"), ("en", "2026-09-22", "2026-09-23")],
)
def test_printed_dates_change_at_tehran_midnight(language: str, before: str, after: str) -> None:
    html = render(
        {
            "version": 1,
            "sections": [
                {"type": "degree", "completed_at": "2026-09-22T20:29:59Z"},
                {"type": "employment", "completed_at": "2026-09-22T20:30:00+00:00"},
                {"type": "certificate", "completed_at": "2026-09-23T00:00:00+04:00"},
                {"type": "identity", "completed_at": None},
            ],
        },
        lang=language,
        viewer="Reviewer",
        generated_at=datetime(2026, 9, 22, 20, 31, tzinfo=UTC),
    )
    assert html.count(f"<td>{before}</td>") == 2
    assert html.count(f"<td>{after}</td>") == 1
    assert "<td>—</td>" in html
    assert f"Reviewer · {after}" in html
