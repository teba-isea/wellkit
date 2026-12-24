"""Fields added after a file was written, and numbers from NumPy."""

import json
import subprocess
import sys
from dataclasses import dataclass, field
from datetime import date

import numpy as np
import pytest

from wellkit import WellkitError, call, decline, dumps, from_dict, loads, production, serialize, to_dict
from wellkit._registry import added_later, release_number
from wellkit.serialize import _export


@dataclass(frozen=True)
class Reading:
    """A record as it could look after 0.10.0 added three fields to it."""

    volume_bbl: float
    source: str = field(default="measured", metadata=added_later("0.10.0", old_files_mean="unknown"))
    doubled_bbl: float = field(init=False, metadata=added_later("0.10.0", old_files_mean=None))
    complete: bool = True

    def __post_init__(self):
        object.__setattr__(self, "doubled_bbl", 2 * self.volume_bbl)


@pytest.fixture
def reading(monkeypatch):
    monkeypatch.setitem(serialize._RECORDS, "decline.Reading", Reading)
    monkeypatch.setitem(serialize._NAMES, Reading, "decline.Reading")
    return lambda version, **data: {"type": "decline.Reading", "wellkit": version, "data": data}


@pytest.mark.parametrize("version", ["0.7.0", "0.9.12", "0.9", "0.9.0rc1", "0.9.5.dev3", "0.9.0+local"])
def test_an_older_file_loads_with_the_value_that_old_files_mean(reading, version):
    value = from_dict(reading(version, volume_bbl=5, complete=True))
    assert value == Reading(5, "unknown") and value != Reading(5)
    assert value.doubled_bbl == 10
    assert loads(dumps(value)) == value


@pytest.mark.parametrize("version", ["0.10", "0.10.0", "0.10.0.0", "0.10.1", "0.11", "1", "1.0.0",
                                     "0.10rc1", "0.10.0rc1", "0.10.0.dev3", "0.11.0.dev1",
                                     "0+unknown", "x", "0.9.", "-1", "9" * 5000])
def test_a_marked_field_is_required_from_the_version_that_added_it(reading, version):
    with pytest.raises(WellkitError, match="missing fields for decline.Reading: 'doubled_bbl', 'source'") as caught:
        from_dict(reading(version, volume_bbl=5, complete=True))
    assert caught.value.code == "invalid_envelope"


@pytest.mark.parametrize("marked", ["0.10", "0.10.0"])
def test_versions_compare_as_padded_numbers(marked):
    since = release_number(marked)
    assert all(release_number(older) < since for older in ("0", "0.2", "0.9", "0.9.99", "0.9.1rc2"))
    assert all(release_number(same) == since for same in ("0.10", "0.10.0", "0.10.0rc1", "0.10.dev4"))
    assert all(release_number(newer) > since for newer in ("0.10.0.1", "0.10.1.dev1", "0.11", "0.100", "1"))


def test_a_missing_field_without_a_mark_is_refused_by_name(reading):
    # The default of ``complete`` is not taken: an old file never said the month was complete.
    with pytest.raises(WellkitError, match="missing fields for decline.Reading: 'complete'$") as caught:
        from_dict(reading("0.7.0", volume_bbl=5))
    assert caught.value.code == "invalid_envelope"
    reply = call("production.persist_monthly", {
        "history": [{"type": "decline.MonthlyVolume", "wellkit": "0.6.0",
                     "data": {"month": "2024-01-01", "volume_bbl": 5}}],
        "as_of": "2024-01-31", "months": 1})
    assert (reply["error"]["code"], reply["error"]["field"]) == ("invalid_envelope", "history")
    assert "missing fields for decline.MonthlyVolume: 'complete'" in reply["error"]["message"]


def test_an_unknown_field_of_a_newer_file_is_refused_by_name():
    stored = to_dict(decline.MonthlyVolume(date(2024, 1, 1), 5))
    stored["data"]["estimated"] = False
    stored["wellkit"] = "9.0.0"
    with pytest.raises(WellkitError, match=r"'estimated'\. Wellkit 9\.0\.0 wrote them.*Update Wellkit") as caught:
        from_dict(stored)
    assert caught.value.code == "invalid_envelope"


HISTORY = [900.0, 850.5, 800.25, 760.0, 700.0, 680.0, 640.0, 610.0, 590.0, 560.0, 540.0, 520.0]


@pytest.mark.parametrize("number", [np.float64, np.int64, np.uint16])
@pytest.mark.parametrize("operation, options", [
    ("production.forecast_monthly", {"model": decline.Exponential()}),
    ("production.compare_monthly", {"model": decline.Hyperbolic(b=0.5)}),
    ("production.persist_monthly", {}),
    ("production.forecast_monthly_with_fallback", {}),
])
def test_a_forecast_from_numpy_numbers_is_saved_with_the_same_values(operation, options, number):
    history = [decline.MonthlyVolume(date(2023, month, 1), number(volume))
               for month, volume in enumerate(HISTORY, 1)]
    result = _export(operation)(history, as_of=date(2023, 12, 31), months=2, **options)
    restored = loads(dumps(result))
    if operation != "production.forecast_monthly_with_fallback":  # Its JSON leaves out ``detail``.
        assert restored == result
    assert to_dict(restored) == to_dict(result)
    stored = json.loads(dumps(history[1]))["data"]["volume_bbl"]
    assert stored == number(HISTORY[1]) and type(stored) in (int, float)


@pytest.mark.parametrize("value, plain", [
    (np.float64(0.1), 0.1), (np.float32(0.1), 0.10000000149011612), (np.int8(-3), -3),
    (np.uint64(2**64 - 1), 2**64 - 1), (np.bool_(True), True), (np.bool_(False), False),
])
def test_a_numpy_number_is_written_as_the_same_plain_number(value, plain):
    assert to_dict(value) == to_dict(plain)
    assert to_dict([value, {"x": (value,)}]) == to_dict([plain, {"x": (plain,)}])
    assert loads(dumps(value)) == value


@pytest.mark.parametrize("complete", [True, False])
def test_a_record_with_a_numpy_boolean_saves_a_json_boolean(complete):
    row = decline.MonthlyVolume(date(2024, 1, 1), 5, complete=np.bool_(complete))
    assert json.loads(dumps(row))["data"]["complete"] is complete
    restored = loads(dumps(row))
    assert restored == row and restored.complete is complete


@pytest.mark.parametrize("value", [np.float64("nan"), np.float32("inf"), np.float64("-inf")])
def test_nonfinite_numpy_numbers_keep_the_rule_of_plain_numbers(value):
    for item in (value, [value], production.VolumeInterval(value, 1, 0.9, 10, 1)):
        with pytest.raises(WellkitError) as caught:
            to_dict(item)
        assert caught.value.code == "non_finite_value"


@pytest.mark.parametrize("value", [np.array([1.0]), np.array(1.0), np.timedelta64(3, "ns"), np.complex128(1)])
def test_arrays_durations_and_complex_numbers_stay_unsupported(value):
    with pytest.raises(WellkitError) as caught:
        to_dict([value])
    assert caught.value.code == "unsupported_serialization"


def test_saving_does_not_import_numpy():
    code = """
import sys
from datetime import date
from wellkit import decline, dumps, loads
row = decline.MonthlyVolume(date(2024, 1, 1), 5)
assert loads(dumps(row)) == row
assert "numpy" not in sys.modules
"""
    subprocess.run([sys.executable, "-I", "-c", code], check=True)
