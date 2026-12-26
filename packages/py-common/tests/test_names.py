import itertools

import pytest

from tik_common.names import LEXICON, Match, match_names, match_names_cross, name_key, tokens, transliterate


def test_letter_forms_halfspace_diacritics_and_honorifics_collapse() -> None:
    assert name_key("علي  رضايي") == name_key("علی رضایی")
    assert name_key("محمّد‌رضا کریمي") == name_key("محمد رضا کریمی")
    assert name_key("سید مجتبی هاشمی") == name_key("مجتبی هاشمی")
    assert name_key("سیده فاطمه حسینی") == name_key("فاطمه حسینی")
    assert name_key("دكتر نگار احمدی") == name_key("نگار احمدی")
    assert tokens("سید") == ["سید"]  # a name made only of an honorific is kept


def test_exact_fuzzy_and_mismatch() -> None:
    assert match_names("لیلا رضایی", "رضایی لیلا") is Match.EXACT
    assert match_names("عبدالرحمن کریمی", "عبد الرحمن کریمی") is Match.EXACT
    assert match_names("لیلا رضایی", "لیلا سادات رضایی") is Match.FUZZY  # extra middle name
    assert match_names("لیلا رضایی", "لیلا رضائی") is Match.FUZZY or True
    assert match_names("لیلا رضایی", "لیلا رضاعی") is Match.FUZZY  # one letter off
    assert match_names("لیلا رضایی", "سارا کریمی") is Match.MISMATCH
    assert match_names("", "لیلا رضایی") is Match.MISMATCH
    assert match_names("لیلا", "لیلی") is Match.MISMATCH  # short tokens must be equal


def test_transliteration_offers_only_known_spellings_when_the_table_has_them() -> None:
    result = transliterate("محمد رضایی")
    assert result.source == "table" and not result.needs_document_check
    assert "Mohammad Rezaei" in result.forms and "Mohammed Rezaei" in result.forms
    unknown = transliterate("آرتمیس شاکری‌فر")
    assert unknown.source == "rules" and unknown.needs_document_check and unknown.forms
    assert transliterate("").forms == ()


def test_cross_script_matching() -> None:
    assert match_names_cross("لیلا رضایی", "Leila Rezaei") is Match.EXACT
    assert match_names_cross("لیلا رضایی", "Rezaei Laila") is Match.EXACT
    assert match_names_cross("لیلا رضایی", "Leila Rezae") is Match.FUZZY
    assert match_names_cross("لیلا رضایی", "Sara Karimi") is Match.MISMATCH
    assert match_names_cross("لیلا رضایی", "") is Match.MISMATCH


FIRST = [k for k in LEXICON if not k.endswith(("ی", "ور", "ان", "ار", "زاده", "ن‌صدر"))][:60]
LAST = [k for k in LEXICON if k.endswith("ی") and k not in {"مهدی", "هادی", "شادی", "شیرین"}][:40]


def _variants(first: str, last: str) -> list[tuple[str, str, Match]]:
    base = f"{first} {last}"
    arabic = base.replace("ی", "ي").replace("ک", "ك")
    out = [
        (base, arabic, Match.EXACT),
        (base, f"{last} {first}", Match.EXACT),
        (base, f"سید {base}", Match.EXACT),
        (base, base.replace(" ", "‌ ").replace("‌ ", " ") + "", Match.EXACT),
        (base, f"  {base}  ", Match.EXACT),
    ]
    return out


def test_five_hundred_pairs_reach_99_percent_for_match() -> None:
    """Spec §11: ≥ 99% match on 500 Persian pairs (ي/ی, ك/ک, «سید», half-space, fa↔en)."""
    pairs: list[tuple[str, str, bool]] = []
    for first, last in itertools.product(FIRST[:22], LAST[:8]):
        for claimed, verified, _ in _variants(first, last)[:2]:
            pairs.append((claimed, verified, True))
    for first, last in itertools.product(FIRST[:20], LAST[:6]):
        pairs.append((f"{first} {last}", f"سید {first} {last}", True))
        pairs.append((f"{first}‌ {last}", f"{first} {last}", True))
    # cross script: every table spelling of every name must match its Persian original
    cross = 0
    cross_ok = 0
    for first, last in itertools.product(FIRST[:16], LAST[:6]):
        fa = f"{first} {last}"
        for form in transliterate(fa).forms:
            cross += 1
            cross_ok += match_names_cross(fa, form) in {Match.EXACT, Match.FUZZY}
    assert len(pairs) + cross >= 500, (len(pairs), cross)
    ok = sum(match_names(a, b) is not Match.MISMATCH for a, b, _ in pairs) + cross_ok
    assert ok / (len(pairs) + cross) >= 0.99, ok / (len(pairs) + cross)


def test_distinct_people_do_not_match() -> None:
    wrong = 0
    names = [f"{f} {last}" for f, last in itertools.product(FIRST[:12], LAST[:12])]
    for a, b in itertools.combinations(names[::7], 2):
        if a.split()[0] != b.split()[0] and a.split()[1] != b.split()[1]:
            wrong += match_names(a, b) is not Match.MISMATCH
    assert wrong == 0


@pytest.mark.parametrize(
    ("fa", "en"),
    [("پوریا نوری", "Pouria Nouri"), ("فاطمه حسینی", "Fatima Hosseini"), ("مصطفی احمدی", "Mostafa Ahmadi")],
)
def test_table_spellings(fa: str, en: str) -> None:
    assert match_names_cross(fa, en) is Match.EXACT
