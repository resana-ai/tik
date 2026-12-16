"""A normalised list of Iranian universities with their former names and mergers (spec §3 "degree").

A university that closed or merged has a ``successor``: the inquiry goes to the legal successor when
it is known, otherwise the result is neutral (``unable_to_verify``), never negative. The list is a
starting point that Tik staff extend; it is not an endorsement or a ranking of any institution.
"""

from dataclasses import dataclass

from tik_common.names import name_key


@dataclass(frozen=True, slots=True)
class University:
    id: str
    name_fa: str
    name_en: str
    aliases: tuple[str, ...] = ()
    successor: str | None = None  # id of the legal successor, when it closed or merged
    closed: bool = False


UNIVERSITIES: tuple[University, ...] = (
    University("uni_tehran", "دانشگاه تهران", "University of Tehran", ("تهران",)),
    University(
        "uni_sharif", "دانشگاه صنعتی شریف", "Sharif University of Technology", ("شریف", "صنعتی شریف", "آریامهر")
    ),
    University(
        "uni_amirkabir",
        "دانشگاه صنعتی امیرکبیر",
        "Amirkabir University of Technology",
        ("پلی‌تکنیک تهران", "امیرکبیر", "پلی تکنیک"),
    ),
    University(
        "uni_kntu",
        "دانشگاه صنعتی خواجه نصیرالدین طوسی",
        "K. N. Toosi University of Technology",
        ("خواجه نصیر", "خواجه نصیرالدین طوسی"),
    ),
    University("uni_beheshti", "دانشگاه شهید بهشتی", "Shahid Beheshti University", ("ملی ایران", "دانشگاه ملی")),
    University("uni_allameh", "دانشگاه علامه طباطبائی", "Allameh Tabataba'i University", ("علامه طباطبایی", "علامه")),
    University("uni_alzahra", "دانشگاه الزهرا", "Alzahra University", ("الزهرا", "الزهراء")),
    University("uni_kharazmi", "دانشگاه خوارزمی", "Kharazmi University", ("تربیت معلم تهران", "خوارزمی")),
    University("uni_modares", "دانشگاه تربیت مدرس", "Tarbiat Modares University", ("تربیت مدرس",)),
    University("uni_iust", "دانشگاه علم و صنعت ایران", "Iran University of Science and Technology", ("علم و صنعت",)),
    University("uni_shirazu", "دانشگاه شیراز", "Shiraz University", ("پهلوی شیراز", "شیراز")),
    University("uni_sutech", "دانشگاه صنعتی شیراز", "Shiraz University of Technology", ("صنعتی شیراز",)),
    University("uni_isfahan", "دانشگاه اصفهان", "University of Isfahan", ("اصفهان",)),
    University("uni_iut", "دانشگاه صنعتی اصفهان", "Isfahan University of Technology", ("صنعتی اصفهان",)),
    University("uni_ferdowsi", "دانشگاه فردوسی مشهد", "Ferdowsi University of Mashhad", ("فردوسی", "مشهد")),
    University("uni_tabriz", "دانشگاه تبریز", "University of Tabriz", ("تبریز", "آذرآبادگان")),
    University("uni_sut", "دانشگاه صنعتی سهند", "Sahand University of Technology", ("سهند",)),
    University("uni_guilan", "دانشگاه گیلان", "University of Guilan", ("گیلان", "رشت")),
    University("uni_mazandaran", "دانشگاه مازندران", "University of Mazandaran", ("مازندران", "بابلسر")),
    University("uni_kashan", "دانشگاه کاشان", "University of Kashan", ("کاشان",)),
    University("uni_yazd", "دانشگاه یزد", "Yazd University", ("یزد",)),
    University("uni_kermanshah", "دانشگاه رازی", "Razi University", ("رازی", "رازی کرمانشاه")),
    University("uni_kurdistan", "دانشگاه کردستان", "University of Kurdistan", ("کردستان",)),
    University("uni_urmia", "دانشگاه ارومیه", "Urmia University", ("ارومیه", "رضائیه")),
    University("uni_birjand", "دانشگاه بیرجند", "University of Birjand", ("بیرجند",)),
    University("uni_zanjan", "دانشگاه زنجان", "University of Zanjan", ("زنجان",)),
    University("uni_semnan", "دانشگاه سمنان", "Semnan University", ("سمنان",)),
    University("uni_arak", "دانشگاه اراک", "Arak University", ("اراک",)),
    University("uni_azad", "دانشگاه آزاد اسلامی", "Islamic Azad University", ("آزاد", "دانشگاه آزاد")),
    University("uni_payamnoor", "دانشگاه پیام نور", "Payame Noor University", ("پیام نور",)),
    University(
        "uni_elmikarbordi",
        "دانشگاه جامع علمی کاربردی",
        "University of Applied Science and Technology",
        ("علمی کاربردی", "جامع علمی-کاربردی"),
    ),
    University("uni_tums", "دانشگاه علوم پزشکی تهران", "Tehran University of Medical Sciences", ("علوم پزشکی تهران",)),
    University(
        "uni_sbmu",
        "دانشگاه علوم پزشکی شهید بهشتی",
        "Shahid Beheshti University of Medical Sciences",
        ("علوم پزشکی شهید بهشتی",),
    ),
    University("uni_sums", "دانشگاه علوم پزشکی شیراز", "Shiraz University of Medical Sciences", ("علوم پزشکی شیراز",)),
    University("uni_iums", "دانشگاه علوم پزشکی ایران", "Iran University of Medical Sciences", ("علوم پزشکی ایران",)),
    University("uni_mums", "دانشگاه علوم پزشکی مشهد", "Mashhad University of Medical Sciences", ("علوم پزشکی مشهد",)),
    University("uni_art", "دانشگاه هنر", "University of Art", ("هنر تهران",)),
    University("uni_soore", "دانشگاه سوره", "Soore University", ("سوره",)),
    University("uni_imam_sadiq", "دانشگاه امام صادق", "Imam Sadiq University", ("امام صادق",)),
    University(
        "uni_tehran_polytech",
        "دانشگاه صنعتی امیرکبیر (پلی‌تکنیک سابق)",
        "Amirkabir University of Technology (former Polytechnic)",
        ("پلی‌تکنیک",),
        successor="uni_amirkabir",
        closed=True,
    ),
    University(
        "uni_melli",
        "دانشگاه ملی ایران",
        "National University of Iran",
        ("دانشگاه ملی",),
        successor="uni_beheshti",
        closed=True,
    ),
    University("uni_pahlavi", "دانشگاه پهلوی", "Pahlavi University", ("پهلوی",), successor="uni_shirazu", closed=True),
    University(
        "uni_aryamehr",
        "دانشگاه صنعتی آریامهر",
        "Aryamehr University of Technology",
        ("آریامهر",),
        successor="uni_sharif",
        closed=True,
    ),
    University(
        "uni_tarbiat_moalem",
        "دانشگاه تربیت معلم",
        "Teacher Training University",
        ("تربیت معلم",),
        successor="uni_kharazmi",
        closed=True,
    ),
)
_INDEX = {u.id: u for u in UNIVERSITIES}


def get(university_id: str) -> University | None:
    return _INDEX.get(university_id)


def search(query: str, limit: int = 15) -> list[University]:
    """Names and former names match on the normalised form (ی/ي، ک/ك، half-space, honorifics)."""
    key = name_key(query)
    if not key:
        return list(UNIVERSITIES[:limit])
    scored: list[tuple[int, University]] = []
    for uni in UNIVERSITIES:
        names = [name_key(uni.name_fa), uni.name_en.casefold(), *[name_key(a) for a in uni.aliases]]
        if any(key == n for n in names):
            scored.append((0, uni))
        elif any(n.startswith(key) for n in names):
            scored.append((1, uni))
        elif any(key in n for n in names) or key in uni.name_en.casefold():
            scored.append((2, uni))
    return [u for _, u in sorted(scored, key=lambda t: (t[0], t[1].closed))][:limit]


def resolve(name: str) -> tuple[University | None, University | None]:
    """``(the university the person named, where the inquiry must go)``: a closed one points to its successor."""
    found = search(name, limit=1)
    if not found:
        return None, None
    uni = found[0]
    target = _INDEX.get(uni.successor) if uni.successor else uni
    return uni, target
