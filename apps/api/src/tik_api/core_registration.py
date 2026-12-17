"""Registration with the shared Resana Core (ecosystem mode).

On the shared Core a product announces itself once at startup: the scopes its apps ask for, the plans
and limits its entitlement checks read, the authority class of every MCP tool (Core's agent policy and
approvals use them), where Core's gateway finds it, and the prompts it runs. Core only issues tokens
for registered scopes, so a product that never registered cannot sign anyone in.

Registration runs in the background, is idempotent and retries with backoff until Core answers; a
failure is logged and never stops the API. Standalone runs (``TIK_PLATFORM_MODE=fake``) never register.
"""

from typing import Any

import anyio
import httpx
import structlog

from tik_api import prompts
from tik_api.events.catalog import EVENTS
from tik_api.mcp.tools import CATALOG, OUTSIDE_SCOPES
from tik_api.settings import Settings

log = structlog.get_logger()

PRODUCT = "tik"

RESOURCES: dict[str, tuple[str, str]] = {
    "packages": ("verification packages and prices", "بسته‌های بررسی سابقه و قیمت‌ها"),
    "requests": ("verification requests", "درخواست‌های استعلام"),
    "reports": ("verification reports", "گزارش‌های استعلام"),
    "consents": ("your consents", "رضایت‌های شما"),
    "checks": ("your own checks, referees and disputes", "بررسی‌ها، معرف‌ها و اعتراض‌های خودتان"),
    "credentials": ("your wallet of verified credentials", "کیف مدارک تأییدشده‌ی شما"),
    "shares": ("shares of your credentials", "اشتراک‌های مدرک‌های شما"),
    "org": ("Tik settings and packages of an organisation", "تنظیمات و بسته‌های سازمان در تیک"),
    "ops": ("Tik staff operations", "عملیات کارکنان تیک"),
}
WRITE_ONLY = {"consents", "checks", "shares", "org", "ops"}
READ_ONLY = {"packages", "reports"}
SCOPES = sorted(
    {
        *(
            f"{PRODUCT}.{resource}:{access}"
            for resource in RESOURCES
            for access in ("read", "write")
            if not (access == "write" and resource in READ_ONLY) and not (access == "read" and resource in WRITE_ONLY)
        ),
        "tik.credentials:read",
        "tik.requests:read",
    }
)
STAFF_ONLY = {f"{PRODUCT}.ops:write"}
ROLES = ["tik_report_reader"]
LIMITS: dict[str, dict[str, Any]] = {
    "checks_included": {"en": "Checks included per month", "fa": "تعداد بررسی در هر ماه", "kind": "count"},
    "members": {"en": "Team members", "fa": "اعضای تیم", "kind": "count"},
    "api_keys": {"en": "API keys", "fa": "کلید API", "kind": "count"},
    "bulk_rows": {"en": "Rows per bulk file", "fa": "ردیف در هر فایل گروهی", "kind": "count"},
    "webhooks": {"en": "Webhooks", "fa": "وب‌هوک", "kind": "flag"},
    "test_mode": {"en": "Test mode", "fa": "حالت آزمایشی", "kind": "flag"},
}
PLANS: list[dict[str, Any]] = [
    {
        "id": "tik-pay-per-check",
        "name_en": "Pay per check",
        "name_fa": "پرداخت برای هر بررسی",
        "default": True,
        "price_month_irr": 0,
        "limits": {"checks_included": 100, "members": 5, "api_keys": 1, "bulk_rows": 20, "webhooks": 1, "test_mode": 1},
    },
    {
        "id": "tik-volume",
        "name_en": "Volume subscription",
        "name_fa": "اشتراک حجمی",
        "price_month_irr": 800_000_000,
        "limits": {
            "checks_included": None,
            "members": 50,
            "api_keys": 5,
            "bulk_rows": 200,
            "webhooks": 1,
            "test_mode": 1,
        },
    },
]


def _scope(name: str) -> dict[str, Any]:
    resource, access = name.split(".", 1)[1].split(":")
    en, fa = RESOURCES[resource]
    return {
        "name": name,
        "description_en": f"{'See' if access == 'read' else 'Manage'} {en}",
        "description_fa": f"{'دیدن' if access == 'read' else 'مدیریت'} {fa}",
        "staff_only": name in STAFF_ONLY,
    }


def manifest(settings: Settings) -> dict[str, Any]:
    events = sorted(EVENTS)
    data: dict[str, Any] = {
        "name_en": "Tik",
        "name_fa": "تیک",
        "app_url": str(settings.public_url).rstrip("/"),
        "roles": ROLES,
        "scopes": [_scope(name) for name in SCOPES],
        "agent_scopes": sorted(OUTSIDE_SCOPES),
        "webhook_events": events,
        "event_topics": sorted({event.rsplit(".", 1)[0] for event in events}),
        "limits": LIMITS,
        "plans": PLANS,
        "actions": {name: authority.value for name, (authority, _) in CATALOG.items()},
        "dsr": True,
    }
    if settings.gateway_base_url:
        data["gateway"] = {"base_url": str(settings.gateway_base_url).rstrip("/")}
    return data


async def register(settings: Settings, http: httpx.AsyncClient | None = None) -> dict[str, Any]:
    if settings.platform_token_url is None:
        raise RuntimeError("TIK_PLATFORM_TOKEN_URL is required to register with Core")
    async with http or httpx.AsyncClient(timeout=settings.platform_timeout_seconds) as client:
        token = await client.post(
            str(settings.platform_token_url),
            data={"grant_type": "client_credentials", "scope": "platform"},
            auth=(settings.platform_client_id, settings.platform_client_secret.get_secret_value()),
        )
        token.raise_for_status()
        headers = {"Authorization": f"Bearer {token.json()['access_token']}"}
        base = str(settings.platform_api_url).rstrip("/")
        body: dict[str, Any] = {}
        if settings.core_register:
            response = await client.put(f"{base}/products/{PRODUCT}", json=manifest(settings), headers=headers)
            response.raise_for_status()
            body = response.json()
        # A Core that preloads manifests still needs each product's templates.
        specs = prompts.load(settings.prompts_dir)
        if not specs:
            raise RuntimeError("Tik prompt files are missing")
        for prompt_id, spec in specs.items():
            registered = await client.put(
                f"{base}/ai/prompts/{prompt_id}",
                json=spec,
                headers=headers,
                timeout=settings.platform_ai_timeout_seconds,
            )
            registered.raise_for_status()
        return body


async def register_until_done(settings: Settings, *, attempts: int = 40, delay: float = 2.0) -> bool:
    for attempt in range(attempts):
        try:
            result = await register(settings)
        except (httpx.HTTPError, RuntimeError, KeyError) as exc:
            log.warning("core_registration_retry", attempt=attempt + 1, error=repr(exc)[:300])
            await anyio.sleep(min(delay * 2**attempt, 30.0))
            continue
        log.info("core_registered", product=PRODUCT, scopes=len(result.get("scopes", [])))
        return True
    log.error("core_registration_gave_up", product=PRODUCT)
    return False
