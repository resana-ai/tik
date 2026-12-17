"""Reference questionnaires (spec §3 "questionnaire"): 8 to 12 questions, a 1-5 scale plus a
behavioural example, versioned per role family and language, under five minutes on a phone.

Nothing here asks about pay, performance reviews, reason for leaving, health, family or anything the
spec marks as out of scope; the redaction pass is a second line of defence, not the first.
"""

from typing import Any

FAMILIES = ("general", "technical", "client")
RELATIONSHIPS = ("manager", "peer", "report", "client")

_SCALE_FA = {"1": "خیلی ضعیف", "3": "قابل قبول", "5": "عالی"}
_SCALE_EN = {"1": "Very weak", "3": "Acceptable", "5": "Excellent"}


def _scale(qid: str, fa: str, en: str) -> dict[str, Any]:
    return {
        "id": qid,
        "kind": "scale",
        "required": True,
        "text": {"fa": fa, "en": en},
        "labels": {"fa": _SCALE_FA, "en": _SCALE_EN},
    }


def _text(qid: str, fa: str, en: str, *, required: bool = False, max_len: int = 600) -> dict[str, Any]:
    return {"id": qid, "kind": "text", "required": required, "max_length": max_len, "text": {"fa": fa, "en": en}}


def _choice(qid: str, fa: str, en: str, options: list[tuple[str, str, str]]) -> dict[str, Any]:
    return {
        "id": qid,
        "kind": "choice",
        "required": True,
        "text": {"fa": fa, "en": en},
        "options": [{"value": v, "label": {"fa": f, "en": e}} for v, f, e in options],
    }


_COMMON_HEAD = [
    _text(
        "context",
        "چند وقت و در چه نقشی با ایشان همکار یا هم‌پروژه بوده‌اید؟",
        "How long, and in what capacity, did you work with this person?",
        required=True,
        max_len=240,
    ),
    _scale(
        "reliability",
        "تا چه اندازه به تعهدات و مهلت‌هایش عمل می‌کرد؟",
        "How reliably did they meet commitments and deadlines?",
    ),
    _scale("quality", "کیفیت کارش را چگونه ارزیابی می‌کنید؟", "How would you rate the quality of their work?"),
    _scale("collaboration", "همکاری با دیگران و کار تیمی‌اش چگونه بود؟", "How well did they collaborate with others?"),
    _scale("communication", "روشنی و صراحت ارتباطش چگونه بود؟", "How clear and direct was their communication?"),
]
_COMMON_TAIL = [
    _scale("feedback", "چگونه بازخورد را می‌پذیرفت و یاد می‌گرفت؟", "How did they respond to feedback and learn?"),
    _scale(
        "ownership",
        "چقدر مسئولیت کار را می‌پذیرفت و ابتکار عمل داشت؟",
        "How much ownership and initiative did they show?",
    ),
    _text(
        "strength",
        "یک نمونه‌ی مشخص از کاری که در آن درخشید بنویسید.",
        "Give one specific example where they did excellent work.",
        required=True,
    ),
    _text("growth", "در چه زمینه‌ای می‌توانست بهتر شود؟ (مثال مشخص)", "Where could they improve? (a specific example)"),
    _choice(
        "again",
        "اگر فرصت بود، دوباره با ایشان کار می‌کردید؟",
        "Would you work with them again, given the chance?",
        [("yes", "بله", "Yes"), ("maybe", "بسته به نقش", "Depends on the role"), ("no", "نه", "No")],
    ),
]
_TECH = [
    _scale("depth", "عمق دانش فنی‌اش را چگونه ارزیابی می‌کنید؟", "How deep was their technical knowledge?"),
    _scale("problem_solving", "در حل مسئله‌های دشوار چگونه عمل می‌کرد؟", "How did they approach hard problems?"),
]
_CLIENT = [
    _scale("responsiveness", "چقدر سریع و قابل‌دسترس بود؟", "How responsive and available were they?"),
    _scale(
        "scope", "چقدر به دامنه و بودجه‌ی توافق‌شده پایبند بود؟", "How well did they keep to the agreed scope and budget?"
    ),
]


def questions_for(family: str, lang: str) -> list[dict[str, Any]]:
    """The question list of one family, text reduced to one language."""
    extra = {"technical": _TECH, "client": _CLIENT}.get(family, [])
    out = []
    for question in [*_COMMON_HEAD, *extra, *_COMMON_TAIL]:
        item = {k: v for k, v in question.items() if k not in {"text", "labels", "options"}}
        item["text"] = question["text"][lang]
        if "labels" in question:
            item["labels"] = question["labels"][lang]
        if "options" in question:
            item["options"] = [{"value": o["value"], "label": o["label"][lang]} for o in question["options"]]
        out.append(item)
    return out


def family_for(relationship: str, role_title: str | None = None) -> str:
    """Role family of the questionnaire: clients get the client form, engineers the technical one."""
    if relationship == "client":
        return "client"
    title = (role_title or "").casefold()
    technical = ("developer", "engineer", "برنامه", "مهندس", "devops", "data", "داده", "طراح", "designer")
    return "technical" if any(word in title for word in technical) else "general"


def validate_answers(questions: list[dict[str, Any]], answers: dict[str, Any]) -> list[str]:
    """Problems in an answer set, as question ids; an empty list means it can be submitted."""
    bad: list[str] = []
    known = {q["id"]: q for q in questions}
    for qid in answers:
        if qid not in known:
            bad.append(qid)
    for question in questions:
        value = answers.get(question["id"])
        if value in (None, ""):
            if question.get("required"):
                bad.append(question["id"])
            continue
        kind = question["kind"]
        if (
            (kind == "scale" and not (isinstance(value, int) and not isinstance(value, bool) and 1 <= value <= 5))
            or (kind == "text" and (not isinstance(value, str) or len(value) > int(question.get("max_length", 600))))
            or (kind == "choice" and value not in {o["value"] for o in question["options"]})
        ):
            bad.append(question["id"])
    return sorted(set(bad))


def free_text_of(questions: list[dict[str, Any]], answers: dict[str, Any]) -> str:
    return "\n".join(str(answers[q["id"]]) for q in questions if q["kind"] == "text" and answers.get(q["id"]))
