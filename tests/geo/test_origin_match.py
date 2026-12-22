"""Local airport-table origin matching. No network."""

from src.geo.airports import match_origin_text


def test_match_iata_dac() -> None:
    matched = match_origin_text("DAC")
    assert matched is not None
    assert matched.iata == "DAC"
    assert matched.city == "Dhaka"


def test_match_city_dhaka() -> None:
    matched = match_origin_text("Dhaka")
    assert matched is not None
    assert matched.iata == "DAC"


def test_garbage_origin_is_unmatched() -> None:
    assert match_origin_text("not a real origin xyz") is None


def test_london_is_ambiguous_across_countries() -> None:
    assert match_origin_text("London") is None
