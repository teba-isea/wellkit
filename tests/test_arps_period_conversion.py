from math import inf, nextafter

import pytest

from wellkit import WellkitError
from wellkit.decline import convert_decline


EXPLICIT = {"from_convention": "nominal", "to_convention": "nominal", "b": 0,
            "from_unit": "fraction", "to_unit": "fraction"}


@pytest.mark.parametrize("b, nominal", [(0, -0.03), (-1, -0.03), (1e-320, 0.03),
                                          (1, 0.03), (2.5, 0.03)])
def test_period_round_trip(b, nominal):
    annual_percent = convert_decline(nominal, from_period_days=1, to_period_days=365.25,
                                     from_convention="nominal", to_convention="secant",
                                     from_unit="fraction", to_unit="percent", b=b)
    recovered = convert_decline(annual_percent, from_period_days=365.25, to_period_days=1,
                                from_convention="secant", to_convention="nominal",
                                from_unit="percent", to_unit="fraction", b=b)
    assert recovered == pytest.approx(nominal, rel=2e-11)


@pytest.mark.parametrize("value, options, code", [
    (True, {}, "invalid_number"),
    (inf, {}, "invalid_number"),
    (0.1, {"b": float("nan")}, "invalid_number"),
    (0.1, {"from_period_days": 0}, "invalid_interval"),
    (0.1, {"to_convention": "effective"}, "invalid_convention"),
    (0.1, {"from_unit": "bbl"}, "invalid_unit"),
    (-0.1, {"b": 2, "to_convention": "secant"}, "invalid_b"),
    (100, {"from_convention": "tangent", "from_unit": "percent"}, "invalid_effective"),
    (1000, {"to_convention": "tangent"}, "numeric_range"),
    (nextafter(1.0, 0.0), {"from_convention": "secant", "b": 800}, "numeric_range"),
    (5e-324, {"from_convention": "secant", "from_unit": "percent"}, "numeric_range"),
])
def test_period_rejections(value, options, code):
    with pytest.raises(WellkitError) as caught:
        convert_decline(value, **(EXPLICIT | {"from_period_days": 1, "to_period_days": 1} | options))
    assert caught.value.code == code


def test_period_ratio_need_not_fit_a_float():
    convert = convert_decline
    assert convert(1e-200, from_period_days=1e-200, to_period_days=1e200, **EXPLICIT) == 1e200
    assert convert(1e200, from_period_days=1e200, to_period_days=1e-200, **EXPLICIT) == 1e-200


def test_conversion_accepts_near_harmonic_and_tiny_inputs():
    for b in (nextafter(1.0, 0.0), 1.0, nextafter(1.0, inf)):
        loss = convert_decline(1e-100, from_period_days=1, to_period_days=30,
                               **(EXPLICIT | {"to_convention": "secant", "b": b}))
        assert loss == pytest.approx(3e-99, rel=1e-14, abs=0)
    assert convert_decline(0, from_period_days=5e-324, to_period_days=1e308,
                           **(EXPLICIT | {"to_convention": "secant", "b": 1e308})) == 0
