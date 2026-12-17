"""Sign in with Resana: OIDC bearer tokens, scopes, the active organisation and its roles.

- Tokens are verified against Resana identity's JWKS (RS256/ES256, issuer, audience ``tik``).
- ``X-Resana-Org`` selects the active organisation; membership and role come from Core's
  authorisation (``/platform/v1/authz/check``), briefly cached.
- Agent tokens carry an ``act`` claim (RFC 8693): a person acts through Copilot, never alone for
  anything that is theirs to confirm (step-up, consent).
- Service tokens (client credentials) never pass a human-only check.
- ``tik.ops:write`` is a staff-only scope: Core grants it to Tik's own staff only.
"""

import os
from collections.abc import Awaitable, Callable
from contextvars import ContextVar
from dataclasses import dataclass, field, replace
from functools import cache
from typing import Annotated, Any

import anyio
import jwt
from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from tik_api.errors import Problem
from tik_api.platform import Platform, get_platform
from tik_api.settings import get_settings

bearer = HTTPBearer(auto_error=False, description="Access token from Sign in with Resana")

ADMIN = ("owner", "admin")
RECRUITER = ("owner", "admin", "recruiter")
READER = ("owner", "admin", "recruiter", "hiring_manager")
VIEWER = ("owner", "admin", "recruiter", "hiring_manager", "viewer")


@dataclass(frozen=True, slots=True)
class Principal:
    sub: str
    scopes: frozenset[str]
    org_id: str | None
    token: str = field(repr=False, default="")
    name: str | None = None
    agent: str | None = None  # set when an agent acts on behalf of `sub`
    kind: str = "user"  # user | service | agent
    step_up: str | None = field(repr=False, default=None)  # X-Step-Up-Token
    run_id: str | None = None  # the agent run of a delegated token (``act.run``)
    client_id: str | None = None  # the OAuth client that obtained the token
    assistant: bool = False  # the agent is Resana's own, not an outside app's

    @property
    def is_agent(self) -> bool:
        return self.agent is not None

    @property
    def is_human(self) -> bool:
        return self.kind == "user" and self.agent is None

    @property
    def subject(self) -> str:
        return f"user:{self.sub}"


# Set by mcp/registry.py around the one route behind a tool, after the tool's approval gate let it
# pass, so that the token is not checked twice. A route for people only still refuses an agent.
CLEARED: ContextVar[Principal | None] = ContextVar("tik_cleared", default=None)


@cache
def _jwks() -> jwt.PyJWKClient:
    return jwt.PyJWKClient(str(get_settings().oidc_jwks_url), cache_keys=True, lifespan=300)


async def decode_token(token: str) -> dict[str, Any]:
    settings = get_settings()
    try:
        key = await anyio.to_thread.run_sync(_jwks().get_signing_key_from_jwt, token)
        claims: dict[str, Any] = jwt.decode(
            token,
            key.key,
            algorithms=["RS256", "ES256"],
            # a person's token is for Resana, a service or delegated token for this product (Core's contract)
            audience=[settings.oidc_audience, "resana"],
            issuer=str(settings.oidc_issuer).rstrip("/"),
            options={"require": ["exp", "iat", "sub"]},
        )
    except (jwt.PyJWTError, jwt.PyJWKClientError) as exc:
        raise Problem(401, "invalid-token", "Invalid or expired token") from exc
    return claims


def actor_of(act: Any) -> tuple[str | None, str | None]:
    """(agent, run id) of an RFC 8693 ``act`` claim. Core's gateway sends ``{sub: "resana-core", run, agent}``
    and nests a chain of delegations: the outermost actor stays, the first run id along the chain is kept."""
    if not isinstance(act, dict) or not act.get("sub"):
        return None, None
    agent = str(act.get("agent") or act["sub"])
    chain: Any = act
    while isinstance(chain, dict):
        run = chain.get("run") or chain.get("run_id")
        if run:
            return agent, str(run)[:120]
        chain = chain.get("act")
    return agent, None


# What the owner of this Resana opened to its own assistant alone (Core's manifest: ``outside:
# false``). It works through a tool of ``mcp/`` and that tool's gate; an agent that calls the API
# itself does not hold these scopes.
ASSISTANT_SCOPES = frozenset(
    {
        "tik.requests:read",
        "tik.checks:write",
    }
)
CORE = "resana-core"


def _is_ours(claims: dict[str, Any]) -> bool:
    """Whether Resana's own assistant is acting. Core's exchange keeps the client that asked first in
    ``azp``: Core itself for a run, or its chat. An outside app or an API key has its own there."""
    listed = os.environ.get("CORE_ASSISTANT_CLIENTS", "resana-copilot").replace(" ", "").split(",")
    act = claims.get("act")
    by_core = isinstance(act, dict) and act.get("sub") == CORE and not act.get("act")
    ours = {CORE, *listed} - {""}
    return by_core and claims.get("token_type") == "exchanged" and claims.get("azp") in ours


def without_tools(principal: Principal) -> Principal:
    """The caller of a route itself: an agent keeps no scope that is for tools only."""
    if not principal.is_agent:
        return principal
    return replace(principal, scopes=principal.scopes - ASSISTANT_SCOPES)


def principal_from_claims(
    claims: dict[str, Any], token: str, org_id: str | None, step_up: str | None = None
) -> Principal:
    # A delegation is scoped by Core, even when this person belongs to several workspaces.
    if claims.get("token_type") == "exchanged" and org_id is not None and org_id != claims.get("org_id"):
        raise Problem(403, "org-mismatch", "Delegation is not valid for this organization")
    scope = claims.get("scope", "")
    scopes = frozenset(scope.split() if isinstance(scope, str) else scope)
    agent, run_id = actor_of(claims.get("act"))
    service = claims.get("token_type") == "service" or claims.get("resana_actor") == "service"
    kind = "agent" if agent else "service" if service else "user"
    # an exchanged token names the organisation it was minted for; a header may only narrow to the same one
    org = org_id or (str(claims["org_id"]) if claims.get("org_id") else None)
    client = claims.get("azp") or claims.get("client_id")
    return Principal(
        sub=str(claims["sub"]),
        scopes=scopes,
        org_id=org,
        token=token,
        name=claims.get("name"),
        agent=agent,
        kind=kind,
        step_up=step_up,
        run_id=run_id,
        client_id=str(client) if client else None,
        assistant=agent is not None and _is_ours(claims),
    )


async def current_principal(
    creds: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)],
    x_resana_org: Annotated[str | None, Header(description="Active organisation id (org_…)")] = None,
    x_step_up_token: Annotated[
        str | None, Header(description="Fresh one-time-code proof for consent, sharing and export")
    ] = None,
) -> Principal:
    if creds is None:
        raise Problem(401, "unauthenticated", "Authentication required")
    cleared = CLEARED.get()
    if cleared is not None and cleared.token == creds.credentials:
        return cleared  # the token was checked a moment ago, in the tool that calls this route
    claims = await decode_token(creds.credentials)
    return without_tools(principal_from_claims(claims, creds.credentials, x_resana_org, x_step_up_token))


CurrentPrincipal = Annotated[Principal, Depends(current_principal)]


def require_scope(scope: str) -> Callable[..., Awaitable[Principal]]:
    async def dependency(principal: CurrentPrincipal) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        return principal

    return dependency


async def ensure_relation(platform: Platform, principal: Principal, *relations: str) -> str:
    """Return the first relation the principal holds on its active org, or raise 403."""
    if principal.org_id is None:
        raise Problem(400, "org-required", "Organization header required")
    for relation in relations:
        if await platform.authz_check(subject=principal.subject, relation=relation, object=f"org:{principal.org_id}"):
            return relation
    raise Problem(403, "forbidden", "Not allowed", required_relation=list(relations))


def require(scope: str, *relations: str, human_only: bool = False) -> Callable[..., Awaitable[Principal]]:
    """Scope + a role in the active organisation (+ optionally "a person, not an agent").

    ``require("tik.requests:write", *RECRUITER)`` passes if the token has the scope and the user
    holds any of the roles on the ``X-Resana-Org`` organisation (default: ``member``).
    """

    async def dependency(
        request: Request,
        principal: CurrentPrincipal,
        platform: Annotated[Platform, Depends(get_platform)],
    ) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if human_only and principal.is_agent:
            raise Problem(403, "human-only", "Only a person can do this")
        request.state.relation = await ensure_relation(platform, principal, *(relations or ("member",)))
        return principal

    return dependency


def require_person(scope: str) -> Callable[..., Awaitable[Principal]]:
    """A signed-in person acting for themselves (the candidate, the wallet owner): scope only,
    no organisation. Agents may *read* through the tools but never do these by themselves."""

    async def dependency(principal: CurrentPrincipal) -> Principal:
        if scope not in principal.scopes:
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if principal.kind == "service":
            raise Problem(403, "human-only", "Only a person can do this")
        return principal

    return dependency


def is_staff(principal: Principal, scope: str = "tik.ops:write") -> bool:
    """Tik staff: Core grants the staff-only scope to staff alone; where a list of user ids is configured
    (a dev or small deployment) the person must be on it too."""
    allowed = get_settings().ops_user_ids
    return scope in principal.scopes and (not allowed or principal.sub in allowed)


def require_staff(scope: str = "tik.ops:write") -> Callable[..., Awaitable[Principal]]:
    async def dependency(principal: CurrentPrincipal) -> Principal:
        if not is_staff(principal, scope):
            raise Problem(403, "insufficient-scope", "Missing scope", required_scope=scope)
        if not principal.is_human:
            raise Problem(403, "human-only", "Only a person can do this")
        return principal

    return dependency


# route dependencies are built once so FastAPI's dependency cache and OpenAPI stay tidy
OrgAdmin = Annotated[Principal, Depends(require("tik.org:write", *ADMIN))]
