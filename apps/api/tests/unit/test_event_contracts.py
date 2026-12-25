"""The published event contracts match the code, carry no personal field and satisfy Core's own checker."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from tik_api.events import catalog

REPO = Path(__file__).resolve().parents[4]
CONTRACTS = REPO / "contracts" / "events"
FORBIDDEN = {
    "name",
    "full_name",
    "first_name",
    "last_name",
    "email",
    "phone",
    "mobile",
    "national_id",
    "national_code",
    "address",
    "text",
    "score",
    "answers",
    "result",
}


def test_contracts_are_current(tmp_path: Path) -> None:
    catalog.main(str(tmp_path))
    for file in tmp_path.glob("*.json"):
        assert json.loads(file.read_text()) == json.loads((CONTRACTS / file.name).read_text()), (
            f"{file.name} is stale: run make events"
        )
    assert {f.name for f in CONTRACTS.glob("*.json")} == {f.name for f in tmp_path.glob("*.json")}


@pytest.mark.parametrize("event_type", sorted(catalog.EVENTS))
def test_the_example_is_a_valid_event_without_personal_data(event_type: str) -> None:
    model = catalog.EVENTS[event_type]
    schema = catalog.schema_for(event_type, model)
    example = schema["examples"][0]
    model.model_validate(example["data"])
    assert example["tenantid"]
    assert not FORBIDDEN & set(model.model_fields), f"{event_type} carries a personal field"


def test_external_ref_comes_back_on_every_request_event() -> None:
    for event_type in (
        "tik.check.completed",
        "tik.reference.completed",
        "tik.request.status_changed",
        "tik.report.ready",
    ):
        assert "external_ref" in catalog.EVENTS[event_type].model_fields


def test_core_checker_accepts_the_contracts() -> None:
    from tests.unit.test_manifest import CORE  # type: ignore[import-not-found]

    if CORE is None:
        pytest.skip("Core's source is not available")
    root = CORE.parent
    result = subprocess.run(  # noqa: S603
        [
            "uv",
            "run",
            "--frozen",
            "--project",
            str(root),
            "python",
            "-m",
            "resana_core.tools.check_event_contracts",
            str(CONTRACTS),
            "--manifest",
            str(REPO / "deploy" / "resana" / "product.yaml"),
        ],
        capture_output=True,
        text=True,
        check=False,
        cwd=root,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    _ = sys
