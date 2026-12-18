"""Reference data the product needs to run: consent texts, standard packages, questionnaires,
the sandbox providers (only where allowed) and the issuer's published state. Idempotent: it runs at
every start and changes nothing that exists."""

from typing import Any, cast

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from tik_api import clock
from tik_api.db import SessionMaker, system_session
from tik_api.domain import consent as consent_domain
from tik_api.domain.questionnaires import FAMILIES, questions_for
from tik_api.ids import new_id
from tik_api.models.core import PLATFORM, ConsentText, Package, Provider
from tik_api.models.people import QuestionnaireTemplate
from tik_api.services import issuer
from tik_api.settings import Settings

log = structlog.get_logger()

STANDARD_PACKAGES: list[dict[str, object]] = [
    {
        "id": "pkg_01J9STD001", "name_fa": "بسته‌ی استاندارد", "name_en": "Standard package", "price": 9_900_000, "sla_days": 3,
        "checks": [
            {"type": "identity", "count": 1},
            {"type": "employment", "count": 2},
            {"type": "reference", "count": 1, "min_referees": 3, "require_manager": True},
        ],
    },
    {
        "id": "pkg_01J9STD002", "name_fa": "هویت", "name_en": "Identity", "price": 900_000, "sla_days": 1,
        "checks": [{"type": "identity", "count": 1}],
    },
    {
        "id": "pkg_01J9STD003", "name_fa": "هویت و مدرک تحصیلی", "name_en": "Identity and degree", "price": 4_800_000, "sla_days": 20,
        "checks": [{"type": "identity", "count": 1}, {"type": "degree", "count": 1}],
    },
    {
        "id": "pkg_01J9STD004", "name_fa": "استعلام معرف‌ها", "name_en": "References", "price": 4_500_000, "sla_days": 7,
        "checks": [{"type": "reference", "count": 1, "min_referees": 3, "require_manager": False}],
    },
    {
        "id": "pkg_01J9STD005", "name_fa": "فریلنسر: هویت و معرف‌ها", "name_en": "Freelancer: identity and references",
        "price": 5_100_000, "sla_days": 7,
        "checks": [{"type": "identity", "count": 1}, {"type": "reference", "count": 1, "min_referees": 2, "require_manager": False}],
    },
]  # fmt: skip

SANDBOX_PROVIDERS = (
    ("sandbox-identity-match", "identity_match"),
    ("sandbox-identity-inquiry", "identity_inquiry"),
    ("sandbox-degree-registry", "degree_registry"),
    ("sandbox-certificate-verifier", "certificate_verifier"),
)


async def ensure_reference_data(session: AsyncSession, settings: Settings) -> None:
    now = clock.now()
    for text in consent_domain.default_texts():
        found = await session.scalar(
            select(ConsentText.id).where(
                ConsentText.check_type == text.check_type,
                ConsentText.lang == text.lang,
                ConsentText.version == text.version,
            )
        )
        if found is None:
            session.add(
                ConsentText(
                    id=new_id("cnt"),
                    check_type=text.check_type,
                    lang=text.lang,
                    version=text.version,
                    body=text.body,
                    body_hash=text.body_hash,
                    effective_from=now,
                    approved_by="launch",
                )
            )
    for spec in STANDARD_PACKAGES:
        if await session.get(Package, str(spec["id"])) is None:
            session.add(
                Package(
                    id=str(spec["id"]),
                    tenant_id=PLATFORM,
                    name_fa=str(spec["name_fa"]),
                    name_en=str(spec["name_en"]),
                    checks=list(cast(list[dict[str, Any]], spec["checks"])),
                    price=int(cast(int, spec["price"])),
                    sla_days=int(cast(int, spec["sla_days"])),
                    lang="fa",
                )
            )
    for family in FAMILIES:
        for lang in ("fa", "en"):
            found = await session.scalar(
                select(QuestionnaireTemplate.id).where(
                    QuestionnaireTemplate.role_family == family,
                    QuestionnaireTemplate.lang == lang,
                    QuestionnaireTemplate.version == 1,
                )
            )
            if found is None:
                session.add(
                    QuestionnaireTemplate(
                        id=new_id("qst"),
                        role_family=family,
                        lang=lang,
                        version=1,
                        questions=questions_for(family, lang),
                        status="active",
                    )
                )
    if settings.allow_sandbox_providers:
        for provider_id, kind in SANDBOX_PROVIDERS:
            if await session.get(Provider, provider_id) is None:
                session.add(
                    Provider(id=provider_id, kind=kind, priority=1000, status="healthy", unit_cost=0, sandbox=True)
                )
    else:  # a sandbox provider must not stay selectable once the setting forbids it
        for provider in (await session.scalars(select(Provider).where(Provider.sandbox.is_(True)))).all():
            provider.status = "disabled"
    await issuer.ensure_issuer_state(session, settings)
    await session.flush()


async def bootstrap(sessionmaker: SessionMaker, settings: Settings) -> None:
    async with system_session(sessionmaker) as session:
        await ensure_reference_data(session, settings)
    log.info("reference_data_ready")
