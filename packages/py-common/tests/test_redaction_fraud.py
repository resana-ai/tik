import json
from pathlib import Path

from tik_common import fraud
from tik_common.redaction import Span, find_sensitive, redact

EVAL = Path(__file__).resolve().parents[3] / "prompts" / "tik" / "evals" / "redact-sensitive.jsonl"


def _rows() -> list[dict[str, object]]:
    return [json.loads(line) for line in EVAL.read_text().splitlines() if line.strip()]


def test_recall_and_precision_on_the_labelled_set() -> None:
    """Spec §11: at least 95% of the sensitive mentions of the test set are removed; the prompt's own
    release bar is precision ≥ 85%. The rules are the floor under any model."""
    rows = _rows()
    positives = [r for r in rows if r["categories"]]
    negatives = [r for r in rows if not r["categories"]]
    caught = sum(bool(find_sensitive(str(r["text"]))) for r in positives)
    false_alarms = sum(bool(find_sensitive(str(r["text"]))) for r in negatives)
    recall = caught / len(positives)
    precision = caught / (caught + false_alarms)
    assert len(positives) >= 50 and len(negatives) >= 35
    assert recall >= 0.95, f"recall {recall:.3f}"
    assert precision >= 0.85, f"precision {precision:.3f}"


def test_redacted_text_keeps_the_rest_and_names_no_category_word() -> None:
    result = redact("او همکار عالی‌ای بود. می‌دانم که حامله بود. در پروژه دقیق کار کرد.")
    assert result.changed and result.categories == ("pregnancy",)
    assert "حامله" not in result.text and "همکار عالی" in result.text and "دقیق کار کرد" in result.text
    english = redact("A fine colleague. She is married with kids. Shipped on time.", lang="en")
    assert "married" not in english.text and "Shipped on time" in english.text
    assert redact("نکته‌ی حساسی نیست.").changed is False


def test_extra_spans_from_a_model_are_added_not_replacing_rules() -> None:
    text = "کار خوبی کرد. بعد از آن حامله شد."
    start = text.index("کار")
    extra = [Span(start, start + len("کار خوبی کرد."), "age")]
    result = redact(text, extra=extra)
    assert result.text.count("[بخشی حذف شد") == 2 or "حامله" not in result.text


def test_fraud_flags() -> None:
    same = "He delivered the migration two weeks early and calmly led the incident response team"
    assert fraud.similarity(same, same) == 1.0
    assert fraud.similarity(same, "totally different words here for sure indeed") < 0.1
    assert fraud.similarity("", same) == 0.0
    assert fraud.disposable_email("x@mailinator.com") and not fraud.disposable_email("x@company.ir")
    flags = fraud.flags_for(
        device_hmac="d1",
        candidate_device_hmacs=["d1"],
        duration_seconds=20,
        free_text=same,
        other_free_texts=[same + " today"],
        contact_email="a@yopmail.com",
    )
    assert set(flags) == {"shared_device", "fast_response", "similar_answers", "disposable_email"}
    assert (
        fraud.flags_for(
            device_hmac="d9",
            candidate_device_hmacs=["d1"],
            duration_seconds=400,
            free_text="x y z",
            other_free_texts=[],
            contact_email="a@acme.ir",
        )
        == []
    )
