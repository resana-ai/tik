"""The HTML of a report, rendered to PDF by Core ``documents`` (spec §3 "report: web + PDF").

Plain, printable and bilingual: right-to-left in Persian, one table per check with its source, method,
assurance level and date. No score, no recommendation, no national code, birth date or photo.
"""

from datetime import datetime
from html import escape
from typing import Any
from zoneinfo import ZoneInfo

from tik_common.jalali import to_jalali
from tik_common.persian import to_persian_digits

TYPE_FA = {
    "identity": "هویت",
    "degree": "مدرک تحصیلی",
    "employment": "سابقه‌ی کار",
    "certificate": "گواهی",
    "reference": "معرف‌ها",
}
TYPE_EN = {
    "identity": "Identity",
    "degree": "Degree",
    "employment": "Employment",
    "certificate": "Certificate",
    "reference": "References",
}
RESULT_FA = {
    "verified": "تأییدشده",
    "discrepancy": "مغایرت",
    "not_verified": "تأیید نشد",
    "unable_to_verify": "قابل تأیید نبود (خنثی)",
}
RESULT_EN = {
    "verified": "Verified",
    "discrepancy": "Discrepancy",
    "not_verified": "Not verified",
    "unable_to_verify": "Unable to verify (neutral)",
}
LEVEL_FA = {"source_verified": "تأیید از منبع", "document_reviewed": "بررسی سند", "self_declared": "اظهار شخص"}
LEVEL_EN = {
    "source_verified": "Source verified",
    "document_reviewed": "Document reviewed",
    "self_declared": "Self-declared",
}
METHOD_FA = {
    "provider_match": "تطبیق از ارائه‌دهنده",
    "document_review": "بررسی سند",
    "work_email": "ایمیل سازمانی",
    "employer_confirmation": "تأیید کارفرما",
    "official_registry": "مرجع رسمی",
    "manual": "بررسی دستی",
}
METHOD_EN = {
    "provider_match": "Provider match",
    "document_review": "Document review",
    "work_email": "Work e-mail",
    "employer_confirmation": "Employer confirmation",
    "official_registry": "Official registry",
    "manual": "Manual review",
}


def _date(value: Any, fa: bool) -> str:
    if not value:
        return "—"
    if isinstance(value, str):
        value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if isinstance(value, datetime) and value.tzinfo is not None:
        value = value.astimezone(ZoneInfo("Asia/Tehran"))
    if fa:
        j = to_jalali(value.date())
        return to_persian_digits(f"{j.year:04d}/{j.month:02d}/{j.day:02d}")
    return str(value.strftime("%Y-%m-%d"))


def render(report: dict[str, Any], *, lang: str, viewer: str | None = None, generated_at: Any = None) -> str:
    fa = lang == "fa"
    types, results, levels, methods = (
        (TYPE_FA, RESULT_FA, LEVEL_FA, METHOD_FA) if fa else (TYPE_EN, RESULT_EN, LEVEL_EN, METHOD_EN)
    )
    rows: list[str] = []
    for section in report["sections"]:
        lines = [f"<h2>{escape(types.get(section['type'], section['type']))}</h2><table>"]
        if section.get("result"):
            lines.append(
                f"<tr><th>{'نتیجه' if fa else 'Result'}</th><td>{escape(results.get(section['result'], section['result']))}</td></tr>"
            )
        elif section.get("status"):
            lines.append(f"<tr><th>{'وضعیت' if fa else 'Status'}</th><td>{escape(str(section['status']))}</td></tr>")
        if section.get("assurance_level"):
            lines.append(
                f"<tr><th>{'سطح اطمینان' if fa else 'Assurance'}</th><td>{escape(levels.get(section['assurance_level'], section['assurance_level']))}</td></tr>"
            )
        if section.get("method"):
            lines.append(
                f"<tr><th>{'روش' if fa else 'Method'}</th><td>{escape(methods.get(section['method'], section['method']))}</td></tr>"
            )
        if section.get("source"):
            lines.append(f"<tr><th>{'منبع' if fa else 'Source'}</th><td>{escape(str(section['source']))}</td></tr>")
        if section.get("environment") == "sandbox":
            lines.append(
                f"<tr><th>{'محیط' if fa else 'Environment'}</th><td><b>{'آزمایشی (Sandbox) — از منبع واقعی نیست' if fa else 'Sandbox — not from a real source'}</b></td></tr>"
            )
        lines.append(f"<tr><th>{'تاریخ' if fa else 'Date'}</th><td>{_date(section.get('completed_at'), fa)}</td></tr>")
        claimed, verified = section.get("claimed") or {}, section.get("verified") or {}
        for key in dict.fromkeys([*claimed, *verified]):
            lines.append(
                f"<tr><th>{escape(key)}</th><td>{'ادعا' if fa else 'Claimed'}: {escape(str(claimed.get(key, '—')))} · {'تأییدشده' if fa else 'Verified'}: {escape(str(verified.get(key, '—')))}</td></tr>"
            )
        if section.get("explanation"):
            lines.append(
                f"<tr><th>{'توضیح' if fa else 'Note'}</th><td>{escape(section['explanation'].get(lang, ''))}</td></tr>"
            )
        if section["type"] == "reference":
            lines.append(
                f"<tr><th>{'پاسخ‌ها' if fa else 'Answered'}</th><td>{section.get('completed_count', 0)} / {section.get('total_count', 0)}</td></tr>"
            )
        lines.append("</table>")
        rows.append("".join(lines))
    notes = "".join(f"<blockquote>{escape(n['text'])}</blockquote>" for n in report.get("candidate_notes", []))
    title = f"{'گزارش استعلام' if fa else 'Verification report'} — v{report['version']}"
    subject = report.get("subject") or {}
    watermark = f"<p class='wm'>{escape(viewer)} · {_date(generated_at, fa)}</p>" if viewer else ""
    return (
        f"<!doctype html><html lang='{lang}' dir='{'rtl' if fa else 'ltr'}'><head><meta charset='utf-8'><title>{escape(title)}</title>"
        "<style>body{font-family:Vazirmatn,Tahoma,sans-serif;color:#111;margin:32px}h1{font-size:20px}h2{font-size:16px;margin:18px 0 6px}"
        "table{border-collapse:collapse;width:100%}th,td{border:1px solid #ccc;padding:6px 8px;text-align:start;font-size:13px}th{background:#f4f4f4;width:28%}"
        ".wm{color:#888;font-size:11px}blockquote{border-inline-start:3px solid #38BDF8;margin:8px 0;padding:4px 10px;background:#f7fbff}</style></head><body>"
        f"<h1>{escape(title)}</h1><p>{escape(subject.get('display_name_fa') or subject.get('display_name_en') or '')} "
        f"{('· ' + escape(subject['display_name_en'])) if subject.get('display_name_en') and subject.get('display_name_fa') else ''}</p>"
        f"{''.join(rows)}"
        f"{'<h2>' + ('توضیح متقاضی' if fa else 'Candidate response') + '</h2>' + notes if notes else ''}"
        f"<p class='wm'>{'این گزارش امتیاز کلی یا توصیه‌ی استخدام ندارد؛ تصمیم با انسان است.' if fa else 'This report has no overall score or hiring recommendation; the decision is a person’s.'}</p>"
        f"{watermark}</body></html>"
    )
