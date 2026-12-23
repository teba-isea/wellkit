"""Independent held-out ratio expectations through the public API."""

import json
from dataclasses import replace
from datetime import date
from itertools import pairwise
from pathlib import Path

from wellkit import WellkitError, multiphase, production_clock, ratio_fit


def evaluate():
    path = Path(__file__).resolve().parents[1] / "specs/cases/monthly-ratio-comparison.json"
    case = json.loads(path.read_text())
    start, split, cutoff = (
        date.fromisoformat(case[key]) for key in ("history_start", "test_start", "test_stop")
    )
    months = [date(year, month, 1) for year in range(start.year, cutoff.year + 1)
              for month in range(1, 13) if start <= date(year, month, 1) <= cutoff]
    oil, water = [
        tuple(production_clock.MonthlyReport(month, end, end, volume, None)
              for (month, end), volume in zip(pairwise(months), case[key], strict=True))
        for key in ("oil_stb", "water_stb")
    ]
    options = {
        "gas_basis": multiphase.GasStandard(*case["gas_basis"]),
        "history_start": start, "test_start": split, "test_stop": cutoff,
        "candidates": (
            ratio_fit.RatioCandidate(label="calendar", domain="time", method="linear"),
            ratio_fit.RatioCandidate(label="cumulative", domain="cumulative", method="linear"),
            ratio_fit.RatioCandidate(label="power", domain="cumulative", method="power"),
        ),
    }
    compare = ratio_fit.compare_monthly_ratio_fits
    expected = case["expected"]
    result = compare("WOR", oil, water, **options)
    calendar, cumulative, power = result.outcomes
    assert result.scoring_basis == "conditional on primary"
    assert result.history_rows[0].observed_ratio == 0
    assert result.history_rows[0].scored
    assert len(cumulative.fit.fit_months) == 24
    assert result.scored_months == expected["test_months"]
    volume, ratio = cumulative.errors
    assert volume.rmse < calendar.errors[0].rmse
    assert volume.rmse < expected["max_rmse"] and ratio.rmse < expected["max_rmse"]
    assert [row.month for row in cumulative.predictions] == months[24:-1]
    assert cumulative.test_months == tuple(months[24:-1])
    for prediction, primary, associated in zip(
        cumulative.predictions, oil[24:], water[24:], strict=True
    ):
        assert abs(prediction.associated_volume - associated.volume) < expected["max_rmse"]
        assert abs(prediction.ratio - associated.volume / primary.volume) < expected["max_rmse"]
    assert power.status == "failed" and power.failure.stage == "fit"
    assert power.failure.code == expected["power_failure"]
    assert power.errors == power.predictions == power.test_months == ()

    short = compare("WOR", oil, water,
                    **dict(options, test_stop=date.fromisoformat(expected["short_test_stop"])))
    assert short.scored_months == 2
    assert len(short.outcomes[1].predictions) == 2
    assert short.outcomes[1].errors[0].months == 2

    late = date(cutoff.year, cutoff.month + 1, 1)
    oil_revision = replace(oil[0], available_on=late, volume=oil[0].volume - 1)
    water_revision = replace(water[1], available_on=late, volume=water[1].volume + 1)
    assert compare("WOR", (*oil, oil_revision), (*water, water_revision), **options) == result
    train_reports = tuple(report for report in oil if report.available_on <= split)
    scored_oil = (*train_reports, *(replace(report, volume=report.volume + 1) for report in oil[24:]))
    assert tuple(row.fit for row in compare("WOR", scored_oil, water, **options).outcomes) == (
        calendar.fit, cumulative.fit, power.fit
    )
    for revised_oil, revised_water in (
        ((replace(oil_revision, available_on=split), *oil[1:]), water),
        (oil, (water[0], replace(water_revision, available_on=split), *water[2:])),
    ):
        control = compare("WOR", revised_oil, revised_water, **options)
        assert control.outcomes[1].fit is not None
        assert control.outcomes[1].fit != cumulative.fit

    late_training = replace(water_revision, available_on=months[25])
    assert compare("WOR", oil, (*water, late_training), **options) == result

    candidates = options["candidates"][:2]
    gas = tuple(replace(report, volume=report.volume * 1_000_000) for report in oil)
    gas_result = compare("CGR", gas, water, **dict(options, candidates=candidates))
    assert gas_result.outcomes[1].errors[0].rmse < expected["max_rmse"]

    zero_water = (*water[:24], replace(water[24], volume=0), *water[25:])
    zero = compare("WOR", oil, zero_water, **options)
    assert zero.test_rows[0].scored and zero.test_rows[0].observed_ratio == 0
    assert zero.scored_months == result.scored_months

    gap_oil = (*oil[:26], *oil[27:])
    gap = compare("WOR", gap_oil, water, **options)
    assert gap.scored_months == 2
    assert gap.test_rows[2].exclusions == ("missing_primary",)
    assert gap.test_rows[3].exclusions == ("unknown_cumulative_primary",)

    closing_oil = sum(case["oil_stb"][:24])
    falling = tuple(replace(associated, volume=primary.volume * (
        (closing_oil - (sum(case["oil_stb"][:index]) + primary.volume / 2)) / 65536
        if index < 24 else 0
    )) for index, (primary, associated) in enumerate(zip(oil, water, strict=True)))
    failed_prediction = compare("WOR", oil, falling, **options).outcomes[1]
    assert failed_prediction.fit is not None and failed_prediction.errors == ()
    assert failed_prediction.failure.stage == "prediction"
    assert failed_prediction.failure.code == "ratio_domain"
    assert failed_prediction.predictions == () and failed_prediction.failure.months

    zero_and_missing = compare("WOR", (*oil[:2], replace(oil[2], volume=0), *oil[3:]),
                               (*water[:2], *water[3:]), **options)
    row = zero_and_missing.history_rows[2]
    assert row.exclusions == ("missing_associated", "zero_primary") and not row.scored
    assert "missing_associated" in repr(row) and "zero_primary" in repr(row)

    try:
        compare("WOR", oil, water, **dict(options, candidates=()))
    except WellkitError as exc:
        assert exc.code == expected["invalid_request"]
    else:
        raise AssertionError("expected invalid_options")

    print(f"Cumulative linear associated-volume RMSE: {cumulative.errors[0].rmse:.3g} STB")


if __name__ == "__main__":
    evaluate()
