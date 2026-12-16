"""Persian name matching and fa↔en transliteration. Deterministic, no model, no network.

* :func:`name_key` — the canonical form two spellings of one name share: unified letters
  (ي/ی، ك/ک)، one space instead of a half-space, no diacritics, no honorifics (سید، سیده، دکتر…).
* :func:`match_names` — ``exact`` / ``fuzzy`` / ``mismatch`` for a claimed and a verified name.
  Reordered given and family names are exact; one extra middle name or one typo is fuzzy.
* :func:`transliterate` — the valid Latin spellings of a Persian name, from a curated table first
  (``Mohammad``/``Mohammed``/``Muhammad``), then a letter-level rule that is flagged as needing a
  document check. The person only ever chooses among these (spec §3 "English name").
* :func:`match_names_cross` — a Persian name against a Latin name (passport) by consonant skeleton.
"""

import re
import unicodedata
from dataclasses import dataclass
from enum import StrEnum

from tik_common.persian import normalize_text

HONORIFICS = frozenset({"سید", "سیده", "میر", "آقای", "اقای", "خانم", "دکتر", "مهندس", "حاج", "حاجی", "استاد", "دکترا"})
_ARABIC_LETTERS = str.maketrans(
    {"آ": "ا", "ئ": "ی", "ء": "", "ـ": "", "ؤ": "و", "ة": "ه", "ۀ": "ه", "أ": "ا", "إ": "ا"}
)
_NON_NAME = re.compile(r"[^\w\s]", re.UNICODE)
_SPACES = re.compile(r"\s+")


class Match(StrEnum):
    EXACT = "exact"
    FUZZY = "fuzzy"
    MISMATCH = "mismatch"


def tokens(name: str) -> list[str]:
    """Name tokens in the canonical form, honorifics removed (a name made only of them is kept)."""
    text = normalize_text(name).replace("‌", " ").translate(_ARABIC_LETTERS)
    text = _NON_NAME.sub(" ", unicodedata.normalize("NFC", text)).casefold()
    parts = [p for p in _SPACES.split(text.strip()) if p]
    kept = [p for p in parts if p not in HONORIFICS]
    return kept or parts


def name_key(name: str) -> str:
    return " ".join(tokens(name))


def _joined(name: str) -> str:
    return "".join(tokens(name))


def edit_distance(a: str, b: str) -> int:
    if a == b:
        return 0
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _similar(a: str, b: str) -> bool:
    """One typo in a token of at least four letters; shorter tokens must be equal."""
    return a == b or (min(len(a), len(b)) >= 4 and edit_distance(a, b) <= 1)


def match_names(claimed: str, verified: str) -> Match:
    """Compare a claimed name with a verified one (any order of given and family names)."""
    a, b = tokens(claimed), tokens(verified)
    if not a or not b:
        return Match.MISMATCH
    if sorted(a) == sorted(b) or "".join(a) == "".join(b) or "".join(sorted(a)) == "".join(sorted(b)):
        return Match.EXACT
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    if len(short) >= 2:
        remaining = list(long_)
        hits = 0
        for token in short:
            found = next((t for t in remaining if _similar(token, t)), None)
            if found is None:
                break
            remaining.remove(found)
            hits += 1
        if hits == len(short) and len(long_) - len(short) <= 1:
            return Match.FUZZY
    joined_a, joined_b = "".join(a), "".join(b)
    if min(len(joined_a), len(joined_b)) >= 6 and edit_distance(joined_a, joined_b) <= 1:
        return Match.FUZZY
    return Match.MISMATCH


# --- transliteration -----------------------------------------------------------------------

# Curated spellings, first form first (the proposed one). Keys are in name_key form.
LEXICON: dict[str, tuple[str, ...]] = {
    "محمد": ("Mohammad", "Mohammed", "Muhammad"),
    "احمد": ("Ahmad", "Ahmed"),
    "علی": ("Ali",),
    "حسن": ("Hasan", "Hassan"),
    "حسین": ("Hossein", "Hosein", "Hussein", "Hossain"),
    "رضا": ("Reza",),
    "مهدی": ("Mahdi", "Mehdi"),
    "مجید": ("Majid",),
    "حمید": ("Hamid",),
    "سعید": ("Saeed", "Saeid", "Said"),
    "امیر": ("Amir",),
    "امین": ("Amin", "Ameen"),
    "ابراهیم": ("Ebrahim", "Ibrahim"),
    "اسماعیل": ("Esmaeil", "Ismail", "Esmail"),
    "یوسف": ("Yousef", "Yusef", "Yoosef"),
    "موسی": ("Mousa", "Musa", "Moosa"),
    "عیسی": ("Issa", "Isa"),
    "مصطفی": ("Mostafa", "Mustafa"),
    "مرتضی": ("Morteza", "Murtaza"),
    "ناصر": ("Naser", "Nasser"),
    "نادر": ("Nader",),
    "بهرام": ("Bahram",),
    "بهزاد": ("Behzad",),
    "بهنام": ("Behnam",),
    "پیمان": ("Peyman", "Payman"),
    "پویا": ("Pouya", "Pooya"),
    "پوریا": ("Pouria", "Pooria"),
    "داریوش": ("Dariush", "Darius"),
    "کیوان": ("Keyvan", "Kayvan"),
    "کامران": ("Kamran",),
    "کاوه": ("Kaveh",),
    "آرش": ("Arash",),
    "آرمان": ("Arman",),
    "آرین": ("Arian", "Aryan"),
    "سینا": ("Sina",),
    "سروش": ("Soroush", "Soroosh"),
    "سامان": ("Saman",),
    "سهراب": ("Sohrab",),
    "شهرام": ("Shahram",),
    "شاهین": ("Shahin",),
    "فرهاد": ("Farhad",),
    "فرزاد": ("Farzad",),
    "فرشید": ("Farshid",),
    "فرید": ("Farid",),
    "هادی": ("Hadi",),
    "هومن": ("Hooman", "Human"),
    "وحید": ("Vahid", "Wahid"),
    "یاسین": ("Yasin", "Yaseen"),
    "یاشار": ("Yashar",),
    "بابک": ("Babak",),
    "بردیا": ("Bardia",),
    "نیما": ("Nima",),
    "نیلوفر": ("Niloofar", "Nilufar", "Niloufar"),
    "نگار": ("Negar",),
    "نسرین": ("Nasrin", "Nasreen"),
    "نرگس": ("Narges", "Nargess"),
    "ندا": ("Neda",),
    "مریم": ("Maryam", "Marjan"),
    "مینا": ("Mina", "Meena"),
    "مهسا": ("Mahsa",),
    "مهناز": ("Mahnaz",),
    "ملیکا": ("Melika", "Malika"),
    "لیلا": ("Leila", "Laila", "Leyla"),
    "لیدا": ("Lida", "Leda"),
    "سارا": ("Sara", "Sarah"),
    "سمیرا": ("Samira",),
    "سحر": ("Sahar",),
    "شیما": ("Shima",),
    "شیرین": ("Shirin",),
    "شادی": ("Shadi",),
    "ساناز": ("Sanaz",),
    "زهرا": ("Zahra", "Zahra"),
    "زینب": ("Zeinab", "Zeynab", "Zainab"),
    "رها": ("Raha",),
    "رویا": ("Roya", "Roia"),
    "پریسا": ("Parisa",),
    "پرستو": ("Parastoo", "Parasto"),
    "پگاه": ("Pegah",),
    "الهام": ("Elham",),
    "الناز": ("Elnaz",),
    "ترانه": ("Taraneh", "Tarane"),
    "ثریا": ("Soraya", "Thuraya"),
    "فاطمه": ("Fatemeh", "Fatima", "Fateme"),
    "فرناز": ("Farnaz",),
    "فرزانه": ("Farzaneh", "Farzane"),
    "فروغ": ("Forough", "Foroogh"),
    "آیدا": ("Ayda", "Aida"),
    "آتنا": ("Atena", "Athena"),
    "آزاده": ("Azadeh", "Azade"),
    "افسانه": ("Afsaneh", "Afsane"),
    "اکرم": ("Akram",),
    "اعظم": ("Azam", "Azzam"),
    "عباس": ("Abbas",),
    "عبدالله": ("Abdollah", "Abdullah"),
    "عبدالرحمن": ("Abdolrahman", "Abdurrahman"),
    "عظیم": ("Azim", "Azeem"),
    "غلامرضا": ("Gholamreza", "Ghulamreza"),
    "قاسم": ("Ghasem", "Qasem", "Kasem"),
    "قدرت": ("Ghodrat", "Qudrat"),
    "کوروش": ("Kourosh", "Kuroush", "Cyrus"),
    "کریم": ("Karim", "Kareem"),
    "کیانوش": ("Kianoush", "Kianosh"),
    "گلناز": ("Golnaz",),
    "گیتی": ("Giti", "Gity"),
    "جواد": ("Javad", "Jawad"),
    "جمشید": ("Jamshid", "Jamshed"),
    "جعفر": ("Jafar", "Jaafar"),
    "جلال": ("Jalal",),
    "چنگیز": ("Changiz", "Chengiz"),
    "خسرو": ("Khosro", "Khosrow", "Khusrau"),
    "خشایار": ("Khashayar",),
    "دانیال": ("Danial", "Daniel"),
    "دانش": ("Danesh",),
    "رامین": ("Ramin",),
    "رامتین": ("Ramtin",),
    "روزبه": ("Roozbeh", "Rouzbeh", "Rozbeh"),
    "ژاله": ("Zhaleh", "Jaleh"),
    "ایمان": ("Iman", "Eman"),
    "ایرج": ("Iraj",),
    "اردلان": ("Ardalan",),
    "اشکان": ("Ashkan",),
    "امید": ("Omid", "Omeed"),
    "ارسلان": ("Arsalan",),
    "افشین": ("Afshin",),
    "منصور": ("Mansour", "Mansoor"),
    "منوچهر": ("Manouchehr", "Manuchehr"),
    "مسعود": ("Masoud", "Massoud"),
    "محسن": ("Mohsen", "Mohsin"),
    "محمود": ("Mahmoud", "Mahmood", "Mahmud"),
    "مهران": ("Mehran",),
    "مهیار": ("Mahyar", "Mehyar"),
    "میلاد": ("Milad",),
    "نوید": ("Navid", "Naveed"),
    "نعیم": ("Naeem", "Naim"),
    "هوشنگ": ("Houshang", "Hushang"),
    "هلیا": ("Helia",),
    "ماهان": ("Mahan",),
    "ماندانا": ("Mandana",),
    "مانی": ("Mani",),
    "یگانه": ("Yeganeh", "Yegane"),
    # family names
    "رضایی": ("Rezaei", "Rezaee", "Rezai", "Rezayi"),
    "احمدی": ("Ahmadi",),
    "محمدی": ("Mohammadi", "Muhammadi"),
    "حسینی": ("Hosseini", "Hoseini", "Husseini"),
    "کریمی": ("Karimi",),
    "موسوی": ("Mousavi", "Musavi", "Moosavi"),
    "صادقی": ("Sadeghi", "Sadeqi", "Sadegi"),
    "قاسمی": ("Ghasemi", "Qasemi", "Kasemi"),
    "جعفری": ("Jafari", "Jaafari"),
    "نوری": ("Nouri", "Noori"),
    "رحیمی": ("Rahimi",),
    "رحمانی": ("Rahmani",),
    "اکبری": ("Akbari",),
    "علوی": ("Alavi",),
    "عباسی": ("Abbasi",),
    "علیزاده": ("Alizadeh", "Alizade"),
    "حسن‌زاده": ("Hasanzadeh", "Hassanzadeh"),
    "اسدی": ("Asadi",),
    "افشار": ("Afshar",),
    "باقری": ("Bagheri", "Baqeri"),
    "بهرامی": ("Bahrami",),
    "پور": ("Pour", "Pur", "Poor"),
    "تقوی": ("Taghavi", "Taqavi"),
    "ثابت": ("Sabet", "Thabet"),
    "جلالی": ("Jalali",),
    "چراغی": ("Cheraghi",),
    "حیدری": ("Heidari", "Haidari"),
    "خانی": ("Khani",),
    "خسروی": ("Khosravi",),
    "دهقان": ("Dehghan", "Dehqan"),
    "رستمی": ("Rostami",),
    "زارعی": ("Zarei", "Zaree"),
    "سلیمانی": ("Soleimani", "Suleimani"),
    "شریفی": ("Sharifi",),
    "صالحی": ("Salehi",),
    "طاهری": ("Taheri",),
    "عسگری": ("Askari", "Asgari"),
    "غفاری": ("Ghaffari", "Gafari"),
    "فتحی": ("Fathi",),
    "فرهادی": ("Farhadi",),
    "قنبری": ("Ghanbari", "Qanbari"),
    "کاظمی": ("Kazemi",),
    "گلستانی": ("Golestani",),
    "لطفی": ("Lotfi",),
    "مرادی": ("Moradi",),
    "منصوری": ("Mansouri", "Mansori"),
    "مهدوی": ("Mahdavi", "Mehdavi"),
    "نجفی": ("Najafi",),
    "نصیری": ("Nasiri",),
    "هاشمی": ("Hashemi",),
    "یزدانی": ("Yazdani",),
    "یوسفی": ("Yousefi", "Yousefy"),
    "شیرازی": ("Shirazi",),
    "اصفهانی": ("Esfahani", "Isfahani"),
    "تهرانی": ("Tehrani",),
    "تبریزی": ("Tabrizi",),
    "مشهدی": ("Mashhadi", "Meshhedi"),
    "کرمانی": ("Kermani",),
    "رشتی": ("Rashti",),
    "بنی‌صدر": ("Banisadr",),
}
_LEX = {name_key(k): v for k, v in LEXICON.items()}

_CONSONANT = {
    "ب": "b", "پ": "p", "ت": "t", "ث": "s", "ج": "j", "چ": "ch", "ح": "h", "خ": "kh", "د": "d",
    "ذ": "z", "ر": "r", "ز": "z", "ژ": "zh", "س": "s", "ش": "sh", "ص": "s", "ض": "z", "ط": "t",
    "ظ": "z", "ع": "", "غ": "gh", "ف": "f", "ق": "gh", "ک": "k", "گ": "g", "ل": "l", "م": "m",
    "ن": "n", "ه": "h", "و": "v", "ی": "y", "ا": "a",
}  # fmt: skip
_VOWELS = set("aeiouy")


def _skeleton_fa(token: str) -> str:
    """Consonants only: the part of a Persian name that every Latin spelling keeps."""
    out: list[str] = []
    for i, ch in enumerate(token):
        if ch in "او" or ch == "ی":
            continue  # vowels, and و/ی whose Latin spelling varies (Mansour/Mansori, Khosravi)
        if ch == "ه" and i == len(token) - 1:
            continue
        out.append(_CONSONANT.get(ch, ""))
    return _skeleton_latin("".join(out))


_LATIN_DIGRAPHS = (
    ("kh", "x"), ("gh", "q"), ("sh", "S"), ("ch", "C"), ("zh", "J"), ("ph", "f"), ("th", "t"),
    ("ck", "k"), ("qu", "q"),
)  # fmt: skip
_LATIN_EQUIV = str.maketrans({"c": "k", "w": "v", "x": "x", "s": "s", "z": "z", "j": "j", "q": "q"})


def _skeleton_latin(text: str) -> str:
    text = re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", text).casefold())
    for digraph, code in _LATIN_DIGRAPHS:
        text = text.replace(digraph, code)
    text = "".join(c for c in text if c not in _VOWELS and c not in "vw")
    text = re.sub(r"(.)\1+", r"\1", text).translate(_LATIN_EQUIV)
    if text.endswith("h"):
        text = text[:-1]
    # s/z/t share spellings of ص ض ط ظ ث ذ: collapse them so "Saeed" and "Zaeed" agree
    return text.replace("q", "g").replace("z", "s").replace("t", "d")


def _rule_based(token: str) -> str:
    """A rough Latin form from the letters: used only when the table has no entry."""
    out: list[str] = []
    for i, ch in enumerate(token):
        if ch == "ا":
            out.append("a" if i else "A")
        elif ch == "و":
            out.append("o" if i else "V")
        elif ch == "ی":
            out.append("i")
        elif ch == "ه":
            out.append("eh" if i == len(token) - 1 else "h")
        else:
            out.append(_CONSONANT.get(ch, ""))
    text = "".join(out)
    # break consonant runs the way a reader would pronounce them
    text = re.sub(r"([bcdfghjklmnpqrstvwxz])(?=[bcdfghjklmnpqrstvwxz]([^aeiou]|$))", r"\1e", text)
    return text[:1].upper() + text[1:]


@dataclass(frozen=True, slots=True)
class Transliteration:
    forms: tuple[str, ...]
    source: str  # "table" (every token known) or "rules" (needs a document check)

    @property
    def needs_document_check(self) -> bool:
        return self.source != "table"


def transliterate(name: str) -> Transliteration:
    """The valid Latin spellings of a Persian name, in the order they are proposed."""
    parts = tokens(name)
    if not parts:
        return Transliteration((), "rules")
    options: list[tuple[str, ...]] = []
    known = True
    for part in parts:
        found = _LEX.get(part)
        if found is None:
            known = False
            options.append((_rule_based(part),))
        else:
            options.append(found)
    combos = [""]
    for choices in options:
        combos = [f"{prefix} {c}".strip() for prefix in combos for c in dict.fromkeys(choices[:3])]
    forms = tuple(dict.fromkeys(combos))[:6]
    return Transliteration(forms, "table" if known else "rules")


def match_names_cross(persian: str, latin: str) -> Match:
    """A Persian name against a Latin one: exact when a table spelling matches, fuzzy on skeletons."""
    wanted = _latin_tokens(latin)
    if not wanted:
        return Match.MISMATCH
    for form in transliterate(persian).forms:
        if sorted(_latin_tokens(form)) == sorted(wanted):
            return Match.EXACT
    fa_parts = tokens(persian)
    if len(fa_parts) == len(wanted):
        keys_fa = sorted(_skeleton_fa(p) for p in fa_parts)
        keys_en = sorted(_skeleton_latin(w) for w in wanted)
        if all(a and a == b for a, b in zip(keys_fa, keys_en, strict=True)):
            return Match.FUZZY
        if all(a and b and _similar(a, b) for a, b in zip(keys_fa, keys_en, strict=True)):
            return Match.FUZZY
    return Match.MISMATCH


def _latin_tokens(text: str) -> list[str]:
    text = unicodedata.normalize("NFKD", text).casefold()
    return [t for t in re.split(r"[^a-z]+", text) if t]
