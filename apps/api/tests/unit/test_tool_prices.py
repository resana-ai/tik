from tik_api.mcp.money import spoken, words


def test_a_price_is_told_in_toman() -> None:
    assert words(7_900_000) == "۷۹۰ هزار تومان" and words(12_500_000) == "۱ میلیون و ۲۵۰ هزار تومان"
    assert words(0) == "۰ تومان"
    told = spoken({"items": [{"price": {"amount": 7_900_000, "currency": "IRR"}, "sla_days": 3}]})
    assert told["items"][0]["price"]["toman"] == 790_000
    assert told["items"][0]["price"]["words"] == "۷۹۰ هزار تومان" and told["items"][0]["sla_days"] == 3
