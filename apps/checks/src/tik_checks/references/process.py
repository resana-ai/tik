"""Redaction, fraud signals and the summary of referee answers.

Rules run first and are always enough to protect a person: a model may add spans and may write a
summary, but it can only remove more text, and a summary point without a valid citation is dropped.
Without a model the employer gets the redacted answers and the label «summary not ready»."""

import re
from typing import Any

import structlog

from tik_checks.core import Core
from tik_common import fraud, redaction

log = structlog.get_logger()
REDACT = "prompts/tik/redact-sensitive"
SUMMARIZE = "prompts/tik/summarize-references"
# a summary reports; it never ranks, scores or recommends (spec §7)
FORBIDDEN = re.compile(
    r"(?i)\b(hire|do not hire|recommend\w*|rank\w*|best candidate|score)\b|پیشنهاد می‌کنم|استخدام (?:کنید|نکنید)|توصیه می‌کنم|امتیاز کلی|بهترین"
)
_DIGITS = re.compile(r"\d+")


async def redact_answers(core: Core, work: dict[str, Any]) -> tuple[dict[str, Any], dict[str, Any]]:
    """Redacted answers (text questions only) and what did the redacting."""
    lang = "fa" if work.get("lang", "fa") == "fa" else "en"
    out: dict[str, Any] = {}
    used_ai = False
    categories: set[str] = set()
    for question in work["questions"]:
        value = work["answers"].get(question["id"])
        if question["kind"] != "text" or not value:
            out[question["id"]] = value
            continue
        text = str(value)
        extra: list[redaction.Span] = []
        answered = await core.run_prompt(REDACT, {"text": text}, locale=lang)
        if answered is not None:
            used_ai = True
            for span in answered[0].get("spans", []):
                at = text.find(str(span.get("text", "")))
                if at >= 0 and span.get("category") in redaction.CATEGORIES:
                    extra.append(redaction.Span(at, at + len(str(span["text"])), str(span["category"])))
        red = redaction.redact(text, lang=lang, extra=extra)
        categories.update(red.categories)
        out[question["id"]] = red.text
    return out, {"by": "rules+ai" if used_ai else "rules", "categories": sorted(categories)}


def flags_for(work: dict[str, Any]) -> list[str]:
    free = "\n".join(
        str(work["answers"][q["id"]]) for q in work["questions"] if q["kind"] == "text" and work["answers"].get(q["id"])
    )
    return fraud.flags_for(
        device_hmac=work.get("device_hmac"),
        candidate_device_hmacs=work.get("candidate_device_hmacs", []),
        other_device_hmacs=work.get("other_device_hmacs", []),
        duration_seconds=work.get("duration_seconds"),
        free_text=free,
        other_free_texts=work.get("other_free_texts", []),
        contact_email=work.get("contact_email"),
    )


def _answer_text(referees: list[dict[str, Any]], citation: dict[str, str]) -> str | None:
    for referee in referees:
        if referee["id"] == citation.get("referee"):
            for answer in referee.get("answers", []):
                if answer["question_id"] == citation.get("question") and answer.get("answer") not in (None, ""):
                    return str(answer["answer"])
    return None


def valid_points(referees: list[dict[str, Any]], points: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Only points whose every citation names an answer that exists, whose numbers come from those
    answers, and that do not rank or recommend. Everything else is dropped, not repaired."""
    kept: list[dict[str, Any]] = []
    for point in points:
        text = str(point.get("text", "")).strip()
        citations = [c for c in point.get("citations", []) if isinstance(c, dict)]
        if not text or not citations or FORBIDDEN.search(text):
            continue
        cited = [_answer_text(referees, c) for c in citations]
        if any(c is None for c in cited):
            continue
        allowed = set(_DIGITS.findall(" ".join(c or "" for c in cited)))
        if not set(_DIGITS.findall(text)) <= allowed:
            continue
        kept.append(
            {"text": text, "citations": [{"referee": c["referee"], "question": c["question"]} for c in citations]}
        )
    return kept


async def summarize(core: Core, check: dict[str, Any], role_title: str | None = None) -> dict[str, Any]:
    """The body of ``POST /internal/v1/checks/{id}/reference-summary``."""
    referees = [
        {"id": r["id"], "relationship": r["relationship"], "answers": r.get("answers", [])}
        for r in check["referees"]
        if r["status"] in {"submitted", "flagged"} and r.get("answers") and r["status"] != "flagged"
    ]
    if not referees:
        return {"points": [], "generated_by": "rules", "summary_ready": False}
    answered = await core.run_prompt(SUMMARIZE, {"role_title": role_title, "referees": referees}, locale="fa")
    if answered is None:
        return {"points": [], "generated_by": "rules", "summary_ready": False}
    points = valid_points(referees, list(answered[0].get("points", [])))
    return {"points": points, "generated_by": "ai", "prompt_version": answered[1], "summary_ready": bool(points)}
