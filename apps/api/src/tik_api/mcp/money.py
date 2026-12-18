"""Prices in the assistant's answers: the API keeps whole rials, people say toman. Tik takes no
amount from the assistant; it only tells prices, so each one is repeated as a person would say it."""

from typing import Any

from tik_common.persian import to_persian_digits


def words(rials: int) -> str:
    """``7_900_000`` rials: «۷۹۰ هزار تومان»."""
    rest, parts = rials // 10, []
    for size, name in ((10**9, " میلیارد"), (10**6, " میلیون"), (10**3, " هزار"), (1, "")):
        count, rest = divmod(rest, size)
        if count:
            parts.append(to_persian_digits(f"{count:,}").replace(",", "٬") + name)
    return f"{' و '.join(parts) or '۰'} تومان"


def spoken(value: Any) -> Any:
    """Every ``{"amount": …, "currency": "IRR"}`` of an answer, with toman and words beside it."""
    if isinstance(value, list):
        return [spoken(item) for item in value]
    if not isinstance(value, dict):
        return value
    out = {key: spoken(item) for key, item in value.items()}
    if out.get("currency") == "IRR" and type(amount := out.get("amount")) is int:
        out |= {"toman": amount // 10, "words": words(amount)}
    return out
