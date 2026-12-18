"""A person who is verified: one subject per Resana account."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api.errors import Problem
from tik_api.ids import new_id
from tik_api.models.core import PERSONAL, Subject
from tik_api.models.platform import UserTombstone


async def ensure_subject(session: AsyncSession, user_id: str) -> Subject:
    """Find or create the subject of an account. The caller's session must see tenant ``personal``
    (a system session or a ``personal_db`` one)."""
    if await session.get(UserTombstone, user_id) is not None:
        raise Problem(410, "account-erased", "This account was erased")
    subject = await session.scalar(select(Subject).where(Subject.user_id == user_id))
    if subject is None:
        subject = Subject(id=new_id("sub"), tenant_id=PERSONAL, user_id=user_id)
        session.add(subject)
        await session.flush()
    return subject
