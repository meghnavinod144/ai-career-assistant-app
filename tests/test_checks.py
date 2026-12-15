"""The plain-code checks: proof, privacy, job filters and scoring."""
import pytest

from app import jobs, privacy, proof, speak


@pytest.mark.parametrize("quote,text,expected", [
    ("Built a FastAPI service", "I built a  FastAPI\nservice.", True),
    ("Python", "Pythonic code", False),
    ("C++", "Knows C and Java", False),
    ("C++", "Knows C++ and Java", True),
    ("led a team of 5", "led a team", False),
    ("", "anything", False),
    ("നാളെ വരും", "ഞാൻ നാളെ വരും.", True),
])
def test_quotes_must_really_be_in_the_text(quote, text, expected):
    assert proof.quote_is_in(quote, text) is expected


def test_new_numbers_are_caught():
    assert proof.new_numbers("Cut costs by 30% in 2026", "Cut costs in 2026") == ["30"]
    assert proof.new_numbers("10,000 users", "10000 users") == []
    assert proof.new_numbers("at 4", "४ बजे") == []
    assert proof.new_numbers("3 things") == ["3"]


def test_contact_details_are_hidden_and_restored():
    text = "Asha Rao, asha@example.com, +91 98765 43210, github.com/asha"
    hidden, found = privacy.hide(text, "Asha Rao")
    for secret in ("Asha", "asha@", "98765", "github.com/asha"):
        assert secret not in hidden
    assert privacy.restore(hidden, found) == text


def test_dates_are_not_mistaken_for_phone_numbers():
    text = "01/2025 - 04/2025, 2022 - 2026, 2022-06-01"
    assert privacy.hide(text)[0] == text


@pytest.mark.parametrize("ad,years", [
    ("5+ years of experience in sales and 2 years of SQL experience", 5),
    ("0-2 years of experience", 0),
    ("We have served customers for 12 years.", None),
    ("New graduates welcome", None),
])
def test_years_needed(ad, years):
    assert jobs.years_needed(ad) == years


def test_place_matching():
    assert jobs.place_fits("Bengaluru, Karnataka", ["india"])
    assert not jobs.place_fits("Indianapolis, Indiana", ["india"])
    assert jobs.place_fits("Anywhere", [])


def need(importance, shown):
    return {"importance": importance, "shown": shown}


def test_missing_must_haves_outweigh_nice_extras():
    weak = jobs.judge([need("must", "no")] * 3 + [need("nice", "yes")] * 4)
    assert weak["label"] == "Not a fit yet"
    assert jobs.judge([need("must", "yes")] * 4)["label"] == "Strong fit"
    assert jobs.judge([need("must", "yes")])["label"] == "Not enough detail in the ad"


def test_wrong_alphabet_is_noticed():
    assert speak.wrong_alphabet("நாளை மீட்டிங்", "Malayalam")
    assert not speak.wrong_alphabet("നാളെ meeting ഉണ്ട്", "Malayalam")
    assert not speak.wrong_alphabet("naale meeting undu", "Malayalam")
    assert not speak.wrong_alphabet("Morgen", "German")
