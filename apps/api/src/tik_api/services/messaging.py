"""Every message Tik asks Core ``comms`` to deliver (spec §3 "notifications").

SMS and messenger texts never hold a result, a national code or a referee's name: only «a new message
in Tik» and a link. E-mail may name the organisation and the kinds of check, never an outcome.
"""

from typing import Any

import structlog

from tik_api.errors import Problem
from tik_api.platform import Platform
from tik_api.platform.models import Notification, Recipient
from tik_api.settings import Settings

log = structlog.get_logger()

CHECK_NAMES = {
    "identity": ("بررسی هویت", "Identity check"),
    "degree": ("مدرک تحصیلی", "Degree"),
    "employment": ("سابقه‌ی کار", "Employment history"),
    "certificate": ("گواهی", "Certificate"),
    "reference": ("استعلام از معرف‌ها", "References"),
}


def check_names(types: list[str], lang: str) -> str:
    idx = 0 if lang == "fa" else 1
    names = [CHECK_NAMES[t][idx] for t in dict.fromkeys(types) if t in CHECK_NAMES]
    return ("، " if lang == "fa" else ", ").join(names)


def sms_text(lang: str, link: str) -> str:
    return f"پیام جدید در تیک: {link}" if lang == "fa" else f"New message in Tik: {link}"


async def send_to_contact(
    platform: Platform,
    *,
    kind: str,  # "mobile" | "email"
    value: str,
    channel: str,
    link: str,
    lang: str,
    subject_fa: str,
    subject_en: str,
    email_body_fa: str,
    email_body_en: str,
    org_id: str | None,
    key: str,
) -> str | None:
    """Send the link to a mobile number or an address; ``None`` when comms could not take it (the
    caller keeps working and the reminder job tries again)."""
    try:
        if kind == "email" or channel == "email":
            body = email_body_fa if lang == "fa" else email_body_en
            return await platform.send_message(
                channel="email",
                to=value,
                subject=subject_fa if lang == "fa" else subject_en,
                body=f"{body}\n\n{link}",
                locale=lang,
                org_id=org_id,
                idempotency_key=key,
            )
        return await platform.send_message(
            channel=channel, to=value, body=sms_text(lang, link), locale=lang, org_id=org_id, idempotency_key=key
        )
    except Problem as exc:
        log.warning("message_not_sent", status=exc.status, kind=kind)
        return None


async def notify_user(
    platform: Platform,
    *,
    user_id: str,
    kind: str,
    title_fa: str,
    title_en: str,
    body_fa: str | None = None,
    body_en: str | None = None,
    link: str | None = None,
    org_id: str | None = None,
    key: str | None = None,
) -> None:
    """An in-app notice; failing to deliver one never fails the business action."""
    try:
        await platform.notify(
            Notification(
                recipient=Recipient(user_id=user_id),
                kind=kind,
                title={"fa": title_fa, "en": title_en},
                body={"fa": body_fa or "", "en": body_en or ""} if body_fa or body_en else None,
                link=link,
                org_id=org_id,
                idempotency_key=key,
            )
        )
    except Problem as exc:
        log.warning("notification_not_sent", kind=kind, status=exc.status)


def portal_link(settings: Settings, path: str, *, lang: str = "fa") -> str:
    """The portal serves Persian at the bare path and never infers English from the browser."""
    prefix = "/en" if lang == "en" and path.startswith(("/c/", "/e/", "/r/")) else ""
    return f"{str(settings.portal_url).rstrip('/')}{prefix}{path}"


def web_link(settings: Settings, path: str) -> str:
    return f"{str(settings.public_url).rstrip('/')}{path}"


def mask_contact(kind: str, value: str) -> str:
    if kind == "mobile":
        from tik_common.phone import mask_phone

        return mask_phone(value)
    local, _, domain = value.partition("@")
    return f"{local[:1]}•••@{domain}"


def contact_blob(**parts: Any) -> str:
    import json

    return json.dumps({k: v for k, v in parts.items() if v}, ensure_ascii=False)
