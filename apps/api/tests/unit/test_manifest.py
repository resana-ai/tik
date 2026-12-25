"""Tik's manifest asks Core for the scopes Tik's calls need, and only those, and is valid for Core v2.

Core checks a scope on every Platform API route (``resana_core/scopes.py``: 403 ``insufficient_scope`` without
it). The API and the checks worker call Core with the ``tik`` service client, which asks for ``platform``: every
core scope the client lists in ``deploy/resana/product.yaml``. These tests read each call in ``HttpPlatform``,
look its route up in Core's own table and hold the manifest to it. They need Core's source: the vendored copy
(``platform/core``), ``RESANA_CORE_SRC`` or a checkout next to this repository; without one they are skipped.
"""

import ast
import importlib.util
import os
import re
from functools import cache
from pathlib import Path
from types import ModuleType

import pytest
import yaml

REPO = Path(__file__).resolve().parents[4]
HTTP_PLATFORM = REPO / "apps" / "api" / "src" / "tik_api" / "platform" / "http.py"
MANIFEST = REPO / "deploy" / "resana" / "product.yaml"


def _core_src() -> Path | None:
    candidates = [
        os.environ.get("RESANA_CORE_SRC"),
        REPO / "platform" / "core" / "src",
        Path("/home/user/resana-core/src"),
    ]
    for candidate in candidates:
        if candidate and (Path(candidate) / "resana_core" / "scopes.py").is_file():
            return Path(candidate)
    return None


CORE = _core_src()
pytestmark = pytest.mark.skipif(CORE is None, reason="Core's source is not available")


@cache
def core_scopes() -> ModuleType:
    assert CORE is not None
    spec = importlib.util.spec_from_file_location("vendored_core_scopes", CORE / "resana_core" / "scopes.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _template(node: ast.expr) -> str | None:
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(str(part.value) if isinstance(part, ast.Constant) else "{}" for part in node.values)
    return None


def tik_calls() -> list[tuple[str, str]]:
    """Every ``self._call(method, path, ...)`` in ``HttpPlatform``: (method, path with ``{}``)."""
    calls: list[tuple[str, str]] = []
    for node in ast.walk(ast.parse(HTTP_PLATFORM.read_text())):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "_call":
            method, path = node.args[0], node.args[1]
            assert isinstance(method, ast.Constant), f"line {node.lineno}: a literal method"
            template = _template(path)
            assert template is not None, f"line {node.lineno}: a literal or f-string path"
            calls.append((str(method.value), template))
    # the checks worker reads a document through Core as well
    calls.append(("POST", "/documents/parse"))
    return calls


def route_of(method: str, path: str) -> tuple[str, tuple[str, ...]] | None:
    scopes = core_scopes()
    probe = path.split("?")[0].replace("{}", "x")
    matches = []
    for (table_method, route), needed in scopes.ROUTE_SCOPES.items():
        pattern = re.sub(r"\{\w+:path\}", ".+", route.removeprefix(scopes.PREFIX))
        pattern = re.sub(r"\{\w+\}", "[^/]+", pattern)
        if table_method == method and re.fullmatch(pattern, probe):
            matches.append((route, needed))
    return min(matches, key=lambda m: m[0].count("{")) if matches else None


def client_scopes(client_id: str) -> list[str]:
    manifest = yaml.safe_load(MANIFEST.read_text())
    (client,) = [c for c in manifest["oidc_clients"] if c["client_id"] == client_id]
    return [str(s) for s in client["scopes"]]


def test_every_platform_call_is_a_route_core_knows() -> None:
    calls = tik_calls()
    assert len(calls) > 25
    unknown = [call for call in calls if route_of(*call) is None]
    assert not unknown, f"Core refuses routes missing from its table: {unknown}"


def test_tik_holds_the_scope_of_every_call() -> None:
    scopes = core_scopes()
    held = scopes.held(scopes.defaults(client_scopes("tik")))
    short = {
        f"{method} {path}": route[1]
        for method, path in tik_calls()
        if (route := route_of(method, path)) and not set(route[1]) <= held
    }
    assert not short, f"tik would get 403 insufficient_scope: {short}"


def test_tik_lists_no_core_scope_it_does_not_use() -> None:
    scopes = core_scopes()
    needed = {s for call in tik_calls() if (route := route_of(*call)) for s in route[1]}
    listed = scopes.listed(client_scopes("tik"))
    unused = [s for s in listed if not scopes.implied(s) & needed]
    assert not unused, f"listed but never called: {unused}"
    broader = [s for s in listed if s.endswith(":write") and s not in needed and s.replace(":write", ":read") in needed]
    assert not broader, f"a :read is enough for {broader}"


def test_the_panel_never_gets_staff_scopes_by_default() -> None:
    scopes = core_scopes()
    listed = client_scopes("tik-web")
    assert "core.admin" in scopes.listed(listed)
    assert "core.admin" not in scopes.defaults(listed)
    assert "core.admin" not in client_scopes("tik-portal")


def test_the_manifest_is_valid_for_core_and_matches_the_code() -> None:
    assert CORE is not None
    import sys

    sys.path.insert(0, str(CORE))
    from resana_core import registry  # type: ignore[import-not-found]

    manifest = registry.load_file(MANIFEST, env={})
    assert registry.over_grants(manifest) == []
    from tik_api.events.catalog import EVENTS
    from tik_api.mcp.tools import AGENT_SCOPES, CATALOG
    from tik_api.security import ASSISTANT_SCOPES

    assert set(manifest.events.publishes) == set(EVENTS)
    assert {name: str(klass) for name, klass in manifest.tools.items()} == {n: a.value for n, (a, _) in CATALOG.items()}
    agent = {s.name for s in manifest.scope_specs() if s.agent}
    assert {s.name for s in manifest.scope_specs() if not s.outside} == ASSISTANT_SCOPES <= agent
    assert agent == AGENT_SCOPES  # no more than the user allowed: see WAITING in mcp/actions.py
    assert not any(s.startswith("core.") for s in manifest.scope_names())
