"""Which providers exist, in what order, and which are healthy (the API holds the shared state)."""

from typing import Any

from tik_checks.providers.base import Kind
from tik_checks.providers.http_json import HttpJsonProvider
from tik_checks.providers.sandbox import all_sandbox
from tik_checks.settings import Settings


def build(settings: Settings) -> dict[str, Any]:
    """Provider id → adapter. Sandbox ones only where allowed; real ones from configuration."""
    adapters: dict[str, Any] = {}
    if settings.allow_sandbox:
        adapters.update({p.id: p for p in all_sandbox()})  # type: ignore[attr-defined]
    for config in settings.providers:
        if config.get("type", "http_json") == "http_json":
            adapters[str(config["id"])] = HttpJsonProvider(config)
    return adapters


def ordered(adapters: dict[str, Any], rows: list[dict[str, Any]], kind: Kind) -> list[Any]:
    """Adapters of one kind in the priority the API says, skipping disabled or open-circuit ones."""
    out: list[Any] = []
    for row in sorted((r for r in rows if r["kind"] == kind), key=lambda r: r["priority"]):
        if row["status"] == "disabled" or row.get("circuit_open"):
            continue
        adapter = adapters.get(row["id"])
        if adapter is not None:
            out.append(adapter)
    return out
