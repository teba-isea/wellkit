"""Tests left out for blank rates are counted."""

from datetime import date, timedelta

from wellkit import last_test, pumped_test as pt


def _test(when, **kwargs):
    values = dict(well="w", date=when, speed_rpm=100, liquid_without_diluent_stb_day=200.0,
                  diluent_rate_stb_day=0.0, intake_pressure_psi=300.0, pressure_basis="absolute",
                  volumetric_efficiency=0.6)
    return pt.PumpedWellTest(**{**values, **kwargs})


def _history():
    return {f"w{i:02d}": tuple(_test(date(2024, 1, 1) + timedelta(30 * k),
                                     liquid_without_diluent_stb_day=200.0 + (i + k) % 5)
                               for k in range(6)) for i in range(12)}


def test_learning_counts_the_tests_left_out_for_a_blank_rate():
    wells = _history()
    blank = _test(date(2024, 8, 1), liquid_without_diluent_stb_day=None,
                  oil_rate_stb_day=150.0, water_rate_stb_day=50.0)
    wells["w00"] += (blank,)
    ask = dict(quantity="liquid_without_diluent", age_limits_days=(31,))
    assert last_test.learn_misses(wells, **ask).tests_skipped_computable == 1
    assert last_test.learn_misses(wells, compute_missing_rates=True,
                                  **ask).tests_skipped_computable == 0
