"""Run the real checks worker against the real API in-process (no network): the same code path as
production, with the sandbox providers and a stub of Core's document and AI services."""

from typing import Any

from httpx import ASGITransport

from tik_checks.api import InternalApi
from tik_checks.providers import registry
from tik_checks.references.loop import ReferencesLoop
from tik_checks.runner import Runner
from tik_checks.settings import Settings


class FakeCore:
    """Core's ``documents`` and ``ai`` for the worker: pages by file id, prompt outputs by prompt id."""

    def __init__(self) -> None:
        self.pages: dict[str, list[str]] = {}
        self.outputs: dict[str, Any] = {}
        self.calls: list[tuple[str, dict[str, Any]]] = []

    async def parse(self, file_id: str, *, kind: str = "document") -> list[str]:
        return self.pages.get(file_id, [])

    async def run_prompt(
        self, prompt_id: str, payload: dict[str, Any], *, org_id: str | None = None, locale: str = "fa"
    ) -> tuple[dict[str, Any], str] | None:
        self.calls.append((prompt_id, payload))
        out = self.outputs.get(prompt_id)
        return (out, f"{prompt_id}@1") if out is not None else None

    async def aclose(self) -> None:
        return None


def worker_settings(**extra: Any) -> Settings:
    return Settings(
        api_url="http://test",
        internal_token="test-internal-token-test-internal-token",
        worker_id="test-worker",
        allow_sandbox=True,
        **extra,
    )  # type: ignore[arg-type]


def build(app: Any, core: FakeCore | None = None) -> tuple[Runner, ReferencesLoop, FakeCore]:
    settings = worker_settings()
    api = InternalApi(settings, transport=ASGITransport(app=app))
    stub = core or FakeCore()
    return Runner(api, stub, registry.build(settings), settings), ReferencesLoop(api, stub), stub  # type: ignore[arg-type]


async def drain(runner: Runner, limit: int = 10) -> int:
    done = 0
    while done < limit and await runner.run_once():
        done += 1
    return done
