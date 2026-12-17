"""Versioned prompts (``prompts/tik/*.json``), registered with Core ``ai`` at start-up."""

import json
from functools import cache
from pathlib import Path
from typing import Any

PREFIX = "prompts/tik/"
NAMES = ("explain-discrepancy", "match-employer-name", "redact-sensitive", "summarize-references")


@cache
def prompts_dir(override: str | None = None) -> Path:
    if override:
        return Path(override)
    here = Path(__file__).resolve()
    for parent in here.parents:
        candidate = parent / "prompts" / "tik"
        if candidate.is_dir():
            return candidate
    return Path("/app/prompts/tik")


def missing(override: str | None = None) -> list[str]:
    """Prompts without a file: production does not start without them (``TIK_PROMPTS_DIR``)."""
    folder = prompts_dir(override)
    return [name for name in NAMES if not (folder / f"{name}.json").is_file()]


def load(override: str | None = None) -> dict[str, dict[str, Any]]:
    """Prompt id (``prompts/tik/<name>``) → its spec; empty when the directory is absent."""
    directory = prompts_dir(override)
    if not directory.is_dir():
        return {}
    return {f"{PREFIX}{path.stem}": json.loads(path.read_text()) for path in sorted(directory.glob("*.json"))}
