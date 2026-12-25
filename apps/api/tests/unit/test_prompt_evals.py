"""The fixed wording for a discrepancy, on the examples a model would be judged by: both values, no judgement."""

import json
from pathlib import Path
from typing import Any

import pytest

from tik_api.domain.rules import explain_discrepancy

EVAL = Path(__file__).resolve().parents[4] / "prompts" / "tik" / "evals" / "explain-discrepancy.jsonl"
ROWS = [json.loads(line) for line in EVAL.read_text("utf-8").splitlines() if line]


@pytest.mark.parametrize("row", ROWS)
def test_the_wording_shows_both_values_and_accuses_nobody(row: dict[str, Any]) -> None:
    said = explain_discrepancy(row["claimed"], row["verified"], {}, {})
    for text in said.values():
        for field, claimed in row["claimed"].items():
            if field in row["verified"] and row["verified"][field] != claimed:
                assert claimed in text
                assert row["verified"][field] in text
        assert not [word for word in row["forbid"] if word in text.casefold()]
