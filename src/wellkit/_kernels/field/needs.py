"""What each field question needs, and what it still gives with less. Plain strings, ready for JSON.

``wellkit.field``'s page shows this table and a test holds the two equal.
"""

_STOPS = "A well stopped, without oil where oil is asked, or without a recent test gets no value."


def _less(missing: str, gives: str, status: str) -> dict:
    return {"missing": missing, "gives": gives, "status": status}


NEEDS = {
    "rates_now": {
        "tables": ["tests", "readings"],
        "needs": ["a recent test with the rate asked and the pump speed",
                  "for the range: past tests of several wells, at least 30 comparisons from 10 wells"],
        "with_less": [_less("enough past comparisons for a range",
                            "the last test, rates brought to the current speed and intake pressure as measured, for tests up to 90 days old",
                            "value_without_range"),
                      _less("a pump speed on the well's tests", "the last test as measured, with no range",
                            "value_without_range")],
    },
    "rate_changes": {
        "tables": ["tests", "pumps", "monthly"],
        "needs": ["a recent test and one 150 to 240 days earlier, both with an oil rate",
                  "for the causes: speed, liquid with diluent, water, diluent and diluent_injection on both",
                  "for the error: 10 pairs of close tests, or relative_errors"],
        "with_less": [
            _less("close pairs for the error", "the change and its causes, not tested against past noise",
                  "value_without_range"),
            _less("water, diluent, speed or total liquid on one test", "the change of oil, without causes",
                  "value_without_range"),
            _less("a test inside the window", "the change from the nearest earlier test, its days said",
                  "other_interval")],
    },
    "forecast": {
        "tables": ["monthly"],
        "needs": ["at least three producing months of oil_stb ending at the last month end",
                  "for the range: 30 past forecasts of different wells or quarters, from at least 10 "
                  "wells, so about two years of months across the field"],
        "with_less": [
            _less("enough past forecasts for a range", "the forecast of each well and their sum",
                  "value_without_range"),
            _less("a month in the middle of the history", "the forecast from the six or more months "
                  "after the gap", "value_without_range")],
    },
    "diluent_need": {
        "tables": ["tests", "wells"],
        "needs": ["a recent test with oil and the diluent injected, target_api, crude_api and diluent_api"],
        "with_less": [_less("the diluent injected", "the diluent needed, not compared", "need_only")],
    },
    "suspect_tests": {
        "tables": ["tests", "pumps"],
        "needs": ["tests with rates", "for the comparison with the past: earlier tests of the well "
                  "and enough comparisons across wells"],
        "with_less": [_less("an earlier test or enough comparisons",
                            "the checks that need no past, listed in column checks", "not_compared")],
    },
}

for _question in NEEDS.values():
    _question["needs"].append(_STOPS)
