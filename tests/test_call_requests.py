"""What ``wellkit.call`` accepts and how it names what a request lacks."""

from wellkit import __version__, call, from_dict, WellkitError

import pytest


def month(version=__version__, **data):
    return {"type": "decline.MonthlyVolume", "wellkit": version, "data": data}


def persist(*rows):
    return call("production.persist_monthly", {"history": list(rows), "as_of": "2024-01-31", "months": 1})


def test_a_field_with_a_default_may_be_left_out_of_a_request():
    short = persist(month(month="2024-01-01", volume_bbl=5))
    assert short["ok"] and short == persist(month(month="2024-01-01", volume_bbl=5, complete=True))


def test_a_stored_file_still_needs_every_field():
    with pytest.raises(WellkitError, match="'complete'"):
        from_dict(month(month="2024-01-01", volume_bbl=5))
    assert persist(month("0.8.0", month="2024-01-01", volume_bbl=5))["error"]["code"] == "invalid_envelope"


def test_every_missing_record_field_is_listed_with_type_and_unit():
    error = persist(month(month="2024-01-01"), month(volume_bbl=5))["error"]
    assert (error["code"], error["field"]) == ("invalid_envelope", "history")
    assert error["context"]["missing"] == [
        {"name": "history[0].volume_bbl", "type": "number", "unit": "bbl"},
        {"name": "history[1].month", "type": "date YYYY-MM-DD", "unit": None}]
    assert all(item["name"] in error["message"] for item in error["context"]["missing"])


def test_missing_arguments_and_fields_are_listed_together():
    error = call("production.persist_monthly", {"history": [month(month="2024-01-01")]})["error"]
    assert error["code"] == "invalid_request"
    assert [item["name"] for item in error["context"]["missing"]] == [
        "as_of", "months", "history[0].volume_bbl"]
