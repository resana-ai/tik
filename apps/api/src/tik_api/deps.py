"""Request-scoped dependencies: the tenant-bound DB session and the Platform client."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api.db import SessionMaker, set_tenant
from tik_api.errors import Problem
from tik_api.models.core import PERSONAL
from tik_api.platform import Platform, get_platform
from tik_api.security import Principal, current_principal

PlatformDep = Annotated[Platform, Depends(get_platform)]


def get_sessionmaker(request: Request) -> SessionMaker:
    sessionmaker: SessionMaker = request.app.state.sessionmaker
    return sessionmaker


async def org_db(
    request: Request, principal: Annotated[Principal, Depends(current_principal)]
) -> AsyncIterator[AsyncSession]:
    """One transaction per request, scoped by RLS to the active organisation."""
    if not principal.org_id:
        raise Problem(400, "org-required", "Organization header required")
    async with get_sessionmaker(request)() as session, session.begin():
        await set_tenant(session, principal.org_id)
        yield session


async def personal_db(request: Request) -> AsyncIterator[AsyncSession]:
    """A person's own wallet, settings and self-initiated checks: tenant ``personal``."""
    async with get_sessionmaker(request)() as session, session.begin():
        await set_tenant(session, PERSONAL)
        yield session


async def system_db(request: Request) -> AsyncIterator[AsyncSession]:
    """Cross-tenant work resolved from a link token, a share id or a person's own id: every use
    filters explicitly by what the token or the caller proves (see ``db.system_session``)."""
    async with get_sessionmaker(request)() as session, session.begin():
        await session.execute(text("SELECT set_config('app.bypass_rls', 'on', true)"))
        yield session


# scope="function": the transaction commits when the handler returns, before the response is sent,
# so a 2xx means the write is stored and the client's next request sees it.
OrgDB = Annotated[AsyncSession, Depends(org_db, scope="function")]
PersonalDB = Annotated[AsyncSession, Depends(personal_db, scope="function")]
SystemDB = Annotated[AsyncSession, Depends(system_db, scope="function")]
