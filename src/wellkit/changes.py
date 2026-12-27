"""Split the change in net crude rate between two tests of a well into factors, and rank wells.

``explain_change`` writes the net crude rate of each test as a product and shares the difference
among its factors with the additive logarithmic mean Divisia index (LMDI). The effects add up to
the change, with nothing left over. This is arithmetic, not cause: it does not say why a factor
changed, or that any lost rate can be recovered. Field units, rates in stock barrels per day, ideal (additive) volumes.
"""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from math import fsum, hypot
from typing import Literal

from ._boundary import public as _public
from ._errors import WellkitError
from ._kernels import changes as _kernel
from ._validation import _iterable, shown
from .pumped_test import PumpedWellTest, _tests, _whole_days, _wells
from .quality import Repeatability
from .well import _date, _number, _rejection
from ._kernels.pumped_test import (basis_missing, basis_reason, blank_reason, computable,
                                   conflict_reason, one_per_date, read_rates)

__stability__ = "stable"

__all__ = ["RateState", "Effect", "InjectionReading", "ReadingDifference", "RateChange", "rate_state", "explain_change", "relative_errors"]

Cause = Literal["pump_displacement", "speed", "efficiency", "rate_per_revolution", "water",
                "diluent", "downtime"]
RateBasis = Literal["producing_day", "calendar_day"]

_PUMP = ("pump_displacement", "speed", "efficiency", "rate_per_revolution")
_INPUTS = ("displacement_bbl_day_per_rpm", "speed_rpm", "liquid_with_diluent_stb_day",
           "water_fraction", "diluent_rate_stb_day")
# Far outside any well on both sides; they keep every intermediate value finite.
_SMALLEST, _LARGEST = 1e-9, 1e9


@dataclass(frozen=True, kw_only=True)
class RateState:
    """One test of a well with a positive displacement pump that may receive diluent.

    ``liquid_with_diluent_stb_day`` is everything measured at surface, injected diluent included, and
    ``water_fraction`` is the water (and sediment) volume fraction of it. ``diluent_rate_stb_day`` is
    the injected diluent, 0 without any. ``diluent_injection="below_pump"`` means it enters under
    the pump intake and goes through the pump; ``"above_pump"`` means it joins the stream after
    the pump, at any depth up to surface, and is not pumped liquid. None means it is not recorded;
    both places are then computed. It has no default.
    ``displacement_bbl_day_per_rpm`` is the pump constant of
    the pump in the well on that date, None when you do not know it. ``uptime_fraction`` is the share of calendar time the well
    produced in the period the test stands for, or None to compare producing-day rates.
    """

    date: date
    displacement_bbl_day_per_rpm: float | None
    speed_rpm: float
    liquid_with_diluent_stb_day: float
    water_fraction: float
    diluent_rate_stb_day: float
    diluent_injection: Literal["below_pump", "above_pump"] | None
    uptime_fraction: float | None


@dataclass(frozen=True, kw_only=True)
class Effect:
    """The part of the change that the arithmetic assigns to one factor.

    ``error_stb_day`` is one standard deviation. Errors of different effects are correlated:
    they do not add to the error of the total.
    """

    cause: Literal[Cause, "pumped_liquid"]
    change_stb_day: float
    error_stb_day: float


@dataclass(frozen=True, kw_only=True)
class InjectionReading:
    """The split under one assumption about where unrecorded diluent enters."""

    before_injection: Literal["below_pump", "above_pump"]
    after_injection: Literal["below_pump", "above_pump"]
    efficiency_before: float | None
    efficiency_after: float | None
    pumped_liquid: Effect
    effects: tuple[Effect, ...]


@dataclass(frozen=True, kw_only=True)
class ReadingDifference:
    """One effect with the diluent below the pump minus the same effect with it above."""

    cause: Literal[Cause, "pumped_liquid"]
    below_minus_above_stb_day: float


@dataclass(frozen=True, kw_only=True)
class RateChange:
    """The change in net crude rate from one test to a later one, split into factors.

    ``effects`` add to ``change_stb_day``; ``downtime`` is among them only on the calendar-day
    basis. ``pumped_liquid`` is the sum of the pump displacement, speed and efficiency effects, so
    ``pumped_liquid`` + water + diluent + downtime is also the change. Both hold to rounding.
    ``pumped_liquid`` and the efficiencies are of the liquid the pump lifts: the liquid with diluent
    less any diluent that joins above the pump.
    ``diagnostics`` holds ``within_reading_error`` when the change is at most twice its error, a
    limit chosen by Wellkit, ``efficiency_above_one`` when a test lifted more than the pump
    constant times the speed, and ``diluent_injection_changed`` when the two tests declare
    different places, ``no_pump_constant`` when a test has no pump constant, so that pump and
    efficiency are one effect, ``rate_per_revolution``, and ``diluent_injection_not_recorded``.

    In that last case ``effects`` is empty and ``pumped_liquid`` and the efficiencies are None,
    since they depend on what is not known: ``readings`` holds the split with the diluent below
    the pump and above it, and ``reading_differences`` what changes between them. The net rates
    and their change are the same in both.
    """

    before_date: date
    after_date: date
    rate_basis: RateBasis
    before_net_stb_day: float
    after_net_stb_day: float
    change_stb_day: float
    error_stb_day: float
    efficiency_before: float | None
    efficiency_after: float | None
    pumped_liquid: Effect | None
    effects: tuple[Effect, ...]
    diagnostics: tuple[str, ...]
    readings: tuple[InjectionReading, ...] = ()
    reading_differences: tuple[ReadingDifference, ...] = ()


@dataclass(frozen=True, kw_only=True)
class _ChangeRow:
    """One well of a batch. ``status`` is "ok" or the code of the refusal in ``reason``.

    ``_explain_latest`` sets ``diagnostics``: ``downtime_not_seen`` when neither test records
    ``uptime_fraction`` and ``uptime_in_one_test_only`` when one does. In both the change is per
    producing day and lost running time does not appear in it.
    """

    well: str
    status: str
    reason: str | None
    before_date: date | None
    after_date: date | None
    change: RateChange | None
    computed_rates: tuple[str, ...] = ()
    diagnostics: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Test:
    """A validated state with what the pump lifts and the net rate, before and after uptime."""

    state: RateState
    pumped: float
    water_retained: float
    diluent_share: float
    producing_net: float
    net: float
    above: bool


def _checked(state, field: str, assumed: str) -> _Test:
    if type(state) is not RateState:
        raise _rejection("invalid_state", field,
                         f"{field} must be a changes.RateState, got {shown(state)}")
    _date(state.date, f"{field}.date")
    def positive(name: str, code: str, unit: str) -> float:
        return _number(getattr(state, name), code, f"{field}.{name}", unit, minimum=_SMALLEST,
                       maximum=_LARGEST)

    if state.displacement_bbl_day_per_rpm is not None:
        positive("displacement_bbl_day_per_rpm", "invalid_displacement", "bbl/d/rpm")
    positive("speed_rpm", "invalid_speed", "rpm")
    total = positive("liquid_with_diluent_stb_day", "invalid_rate", "bbl/d")
    water = _number(state.water_fraction, "invalid_fraction", f"{field}.water_fraction",
                    "fraction", minimum=0, maximum=1)
    diluent = _number(state.diluent_rate_stb_day, "invalid_rate", f"{field}.diluent_rate_stb_day", "bbl/d",
                      minimum=0, maximum=_LARGEST)
    if state.diluent_injection not in (None, "below_pump", "above_pump"):
        raise _rejection("invalid_option", f"{field}.diluent_injection",
                         f"{field}.diluent_injection must be 'below_pump', 'above_pump' or None "
                         "when it is not recorded")
    uptime = 1.0 if state.uptime_fraction is None else _number(
        state.uptime_fraction, "invalid_fraction", f"{field}.uptime_fraction", "fraction",
        minimum=_SMALLEST, maximum=1)
    water_free = total * (1.0 - water)
    producing = water_free - diluent
    if not (producing > 0.0 and producing * uptime > 0.0):
        raise _rejection("no_net_crude", field,
                         f"{field} leaves no positive net crude: {water_free:g} bbl/d water-free "
                         f"liquid, {diluent:g} bbl/d diluent; a logarithm needs a positive rate",
                         value=producing, unit="bbl/d")
    # Diluent that joins above the pump is neither pumped liquid nor a share of what is pumped.
    if (state.diluent_injection or assumed) == "above_pump":
        pumped = total - diluent
        retained, share = producing / pumped, 0.0
    else:
        pumped, retained, share = total, 1.0 - water, diluent / water_free
    return _Test(state, pumped, retained, share, producing, producing * uptime,
                 (state.diluent_injection or assumed) == "above_pump")


def _log_changes(first: _Test, last: _Test, lift: str) -> dict[str, float]:
    """``ln(x1 / x0)`` of each factor; they add to ``ln(net1 / net0)``."""
    a, b = first.state, last.state
    pumped = _kernel.log_ratio(last.pumped, first.pumped)
    speed = _kernel.log_ratio(b.speed_rpm, a.speed_rpm)
    result = {}
    if lift == "efficiency":
        pump = _kernel.log_ratio(b.displacement_bbl_day_per_rpm, a.displacement_bbl_day_per_rpm)
        result["pump_displacement"] = pump
        pumped -= pump
    result["speed"] = speed
    result[lift] = pumped - speed
    result["water"] = _kernel.log_ratio(last.water_retained, first.water_retained)
    result["diluent"] = _kernel.log_ratio(1.0 - last.diluent_share, 1.0 - first.diluent_share)
    if a.uptime_fraction is not None:
        result["downtime"] = _kernel.log_ratio(b.uptime_fraction, a.uptime_fraction)
    return result


def _slopes(test: _Test, lift: str) -> dict[str, tuple[float, dict[str, float]]]:
    """For each input ``p``: ``p d(net)/dp`` and ``p d(ln factor)/dp`` of the factors it enters."""
    state, net = test.state, test.net
    uptime = 1.0 if state.uptime_fraction is None else state.uptime_fraction
    total, water = state.liquid_with_diluent_stb_day, state.water_fraction
    diluent, producing = state.diluent_rate_stb_day, test.producing_net
    above = test.above
    water_free = producing if above else total * (1.0 - water)

    def row(pumped_slope: float, free_slope: float, net_slope: float):
        # p d/dp of the pumped liquid, its water-free part and the producing net crude, which
        # give the factors: efficiency = pumped/(V N), water = free/pumped, diluent = net/free.
        pumped = pumped_slope / test.pumped
        free = free_slope / water_free
        return uptime * net_slope, {lift: pumped, "water": free - pumped,
                                    "diluent": net_slope / producing - free}

    taken = -diluent if above else 0.0
    result = {
        "speed_rpm": (0.0, {"speed": 1.0, lift: -1.0}),
        "liquid_with_diluent_stb_day": row(total, total * (1.0 - water), total * (1.0 - water)),
        "water_fraction": row(0.0, -total * water, -total * water),
        "diluent_rate_stb_day": row(taken, taken, -diluent),
    }
    if lift == "efficiency":
        result["displacement_bbl_day_per_rpm"] = (
            0.0, {"pump_displacement": 1.0, "efficiency": -1.0})
    if state.uptime_fraction is not None:
        result["uptime_fraction"] = (net, {"downtime": 1.0})
    return result


def _errors(relative_errors, names: tuple[str, ...]) -> dict[str, float]:
    unused = {"displacement_bbl_day_per_rpm"}   # given for a set where some wells lack it
    if not isinstance(relative_errors, Mapping) or set(relative_errors) - unused != set(names) - unused \
            or not set(names) <= set(relative_errors):
        got = (sorted(map(str, relative_errors)) if isinstance(relative_errors, Mapping)
               else shown(relative_errors))
        raise _rejection("invalid_error", "relative_errors",
                         f"relative_errors must give exactly {', '.join(names)}, got {got}")
    return {name: _number(relative_errors[name], "invalid_error", f"relative_errors.{name}",
                          "fraction", minimum=0, maximum=1) for name in names}


def _split(before: RateState, after: RateState, assumed: str, relative_errors, lift: str):
    """Both checked tests, the effects and their errors under one assumption of injection."""
    first, last = _checked(before, "before", assumed), _checked(after, "after", assumed)
    names = tuple(n for n in _INPUTS
                  if lift == "efficiency" or n != "displacement_bbl_day_per_rpm")
    if before.uptime_fraction is not None:
        names += ("uptime_fraction",)
    errors = _errors(relative_errors, names)

    logs = _log_changes(first, last, lift)
    pump = [cause for cause in _PUMP if cause in logs]
    mean = _kernel.logarithmic_mean(last.net, first.net)
    values = {cause: mean * value for cause, value in logs.items()}
    values["pumped_liquid"] = mean * fsum(logs[cause] for cause in pump)

    # p d(effect)/dp = ln(x1/x0) dL/dnet p d(net)/dp + L p d(ln(x1/x0))/dp
    sides = []
    for test, other, sign in ((first, last, -1.0), (last, first, 1.0)):
        mean_slope = _kernel.logarithmic_mean_slope(test.net, other.net)
        side = {}
        for name, (net_slope, factor_slopes) in _slopes(test, lift).items():
            row = {cause: value * mean_slope * net_slope
                   + sign * mean * factor_slopes.get(cause, 0.0)
                   for cause, value in logs.items()}
            row["pumped_liquid"] = (
                fsum(logs[cause] for cause in pump) * mean_slope * net_slope
                + sign * mean * fsum(factor_slopes.get(cause, 0.0) for cause in pump))
            row["total"] = sign * net_slope
            side[name] = row
        sides.append(side)
    spread = {cause: [] for cause in (*values, "total")}
    same_pump = before.displacement_bbl_day_per_rpm == after.displacement_bbl_day_per_rpm
    for name in names:
        rows = [side[name] for side in sides]
        if name == "displacement_bbl_day_per_rpm" and same_pump:
            rows = [{cause: rows[0][cause] + rows[1][cause] for cause in rows[0]}]
        for row in rows:
            for cause in spread:
                spread[cause].append(row[cause] * errors[name])
    sigma = {cause: hypot(*parts) for cause, parts in spread.items()}

    def effect(cause: str) -> Effect:
        return Effect(cause=cause, change_stb_day=values[cause], error_stb_day=sigma[cause])

    efficiencies = tuple(
        None if lift != "efficiency" else
        test.pumped / (test.state.displacement_bbl_day_per_rpm * test.state.speed_rpm)
        for test in (first, last))
    return (first, last, sigma["total"], efficiencies, effect("pumped_liquid"),
            tuple(map(effect, logs)))


def explain_change(before: RateState, after: RateState, *,
                   relative_errors: Mapping[str, float]) -> RateChange:
    """Split the change in net crude rate between two tests into factors that add up to it.

    The net rate is ``V N E (1 - s) (1 - f)``, times the uptime ``u`` when both states give one:
    pump constant, speed, efficiency ``E = p / (V N)``, water share ``s`` of the pumped liquid
    ``p`` and diluent share ``f`` of its water-free part. Diluent below the pump makes ``p`` the
    liquid with diluent and ``s`` the water fraction. Diluent above the pump is taken off ``p``, so ``s``
    is the water volume over ``p`` and ``f`` is 0. Each factor gets ``L(net1, net0) ln(x1 / x0)``, with ``L`` the
    logarithmic mean. The split is arithmetic, not cause: an efficiency effect does not show
    wear, gas or slip, and the factors influence one another in a real well.

    ``relative_errors`` gives one standard deviation, as a fraction of the value, for each input
    of ``RateState`` except the date and the place of injection (``uptime_fraction`` only when the states give it). They are
    propagated to first order, independent between inputs and tests, except that an equal pump
    constant in both tests is read as the same pump with one shared error.

    Without the pump constant in either test the two pump factors are one, the liquid the pump
    lifts per revolution. When a test with diluent does not record where it enters, the split is
    computed both ways and returned in ``readings``.
    """
    for field, state in (("before", before), ("after", after)):
        if type(state) is not RateState:
            raise _rejection("invalid_state", field,
                             f"{field} must be a changes.RateState, got {shown(state)}")
        _date(state.date, f"{field}.date")
    if after.date <= before.date:
        raise _rejection("dates_out_of_order", "after.date",
                         f"after.date must be later than before.date, got {after.date} after "
                         f"{before.date}", value=str(after.date), unit="date")
    if (before.uptime_fraction is None) != (after.uptime_fraction is None):
        missing = "before" if before.uptime_fraction is None else "after"
        raise _rejection("unknown_uptime", f"{missing}.uptime_fraction",
                         "uptime_fraction must be given in both tests or in neither")
    states = (before, after)
    lift = ("rate_per_revolution"
            if any(s.displacement_bbl_day_per_rpm is None for s in states) else "efficiency")
    unrecorded = any(s.diluent_injection is None and s.diluent_rate_stb_day != 0 for s in states)
    assumptions = ("below_pump", "above_pump") if unrecorded else ("above_pump",)
    splits = [_split(before, after, assumed, relative_errors, lift) for assumed in assumptions]
    first, last, sigma, efficiencies, pumped, effects = splits[0]

    change = last.net - first.net
    diagnostics = []
    if abs(change) <= 2.0 * sigma:
        diagnostics.append("within_reading_error")
    if any(value is not None and value > 1.0 for split in splits for value in split[3]):
        diagnostics.append("efficiency_above_one")
    if None not in (before.diluent_injection, after.diluent_injection) \
            and before.diluent_injection != after.diluent_injection:
        diagnostics.append("diluent_injection_changed")
    if lift == "rate_per_revolution":
        diagnostics.append("no_pump_constant")
    readings, differences = (), ()
    if unrecorded:
        diagnostics.append("diluent_injection_not_recorded")
        readings = tuple(InjectionReading(
            before_injection=before.diluent_injection or assumed,
            after_injection=after.diluent_injection or assumed,
            efficiency_before=split[3][0], efficiency_after=split[3][1],
            pumped_liquid=split[4], effects=split[5])
            for assumed, split in zip(assumptions, splits))
        below, above = readings
        differences = tuple(ReadingDifference(
            cause=low.cause, below_minus_above_stb_day=low.change_stb_day - high.change_stb_day)
            for low, high in zip((below.pumped_liquid, *below.effects),
                                 (above.pumped_liquid, *above.effects)))
        efficiencies, pumped, effects = (None, None), None, ()
    return RateChange(
        before_date=before.date, after_date=after.date,
        rate_basis="producing_day" if before.uptime_fraction is None else "calendar_day",
        before_net_stb_day=first.net, after_net_stb_day=last.net,
        change_stb_day=change, error_stb_day=sigma,
        efficiency_before=efficiencies[0], efficiency_after=efficiencies[1],
        pumped_liquid=pumped, effects=effects, diagnostics=tuple(diagnostics),
        readings=readings, reading_differences=differences)


_USED_RATES = ("liquid_with_diluent_stb_day", "water_rate_stb_day", "diluent_rate_stb_day")


def rate_state(test: PumpedWellTest, *, balance_tolerance: float,
               uptime_fraction: float | None = None,
               compute_missing_rates: bool = False) -> RateState:
    """The ``RateState`` of one test record, refusing what the test does not say.

    ``uptime_fraction`` wins over that of the record.

    It needs a date, a speed and the liquid with diluent, water and diluent rates, as reported;
    ``compute_missing_rates`` allows computing blank ones (see
    ``pumped_test.PumpedWellTest.rates``). A test whose balances differ by
    more than ``balance_tolerance`` is refused: the split would not add to the reported oil.
    """
    if type(test) is not PumpedWellTest:
        raise _rejection("invalid_tests", "test", "test must be a pumped_test.PumpedWellTest")
    failures = test.balance_failures(balance_tolerance)
    if failures:
        raise _rejection("unbalanced_test", "test",
                         f"the test of {test.date} fails {', '.join(failures)} by more than "
                         f"{balance_tolerance:g}; correct the reported values first")
    rates = read_rates(test, compute_missing_rates)
    if basis_missing(test, "water_rate_stb_day"):
        raise _rejection("unknown_water_cut_basis", "test.water_cut_basis",
                         basis_reason(f"the test of {test.date}"))
    blank = [] if compute_missing_rates else computable(test, *_USED_RATES)
    if blank:
        raise _rejection("rate_computable_not_reported", f"test.{blank[0]}",
                         blank_reason(f"the test of {test.date}", blank))
    missing = [name for name, value in (
        ("date", test.date), ("speed_rpm", test.speed_rpm),
        ("liquid_with_diluent_stb_day", rates.liquid_with_diluent_stb_day),
        ("water_rate_stb_day", rates.water_rate_stb_day),
        ("diluent_rate_stb_day", rates.diluent_rate_stb_day)) if value is None]
    if missing:
        raise _rejection("missing_value", f"test.{missing[0]}",
                         f"the test of {test.date} lacks {', '.join(missing)}")
    total = rates.liquid_with_diluent_stb_day
    if not total > 0:
        raise _rejection("invalid_rate", "test.liquid_with_diluent_stb_day",
                         f"the test of {test.date} has no liquid")
    return RateState(
        date=test.date, displacement_bbl_day_per_rpm=test.displacement_bbl_day_per_rpm,
        speed_rpm=test.speed_rpm, liquid_with_diluent_stb_day=total,
        water_fraction=rates.water_rate_stb_day / total,
        diluent_rate_stb_day=rates.diluent_rate_stb_day,
        diluent_injection=test.diluent_injection,
        uptime_fraction=test.uptime_fraction if uptime_fraction is None else uptime_fraction)


def _rows(wells, one) -> tuple[_ChangeRow, ...]:
    rows = []
    for well in sorted(wells):
        dates, notes = [None, None], {}
        try:
            change = one(wells[well], dates, notes)
            rows.append(_ChangeRow(well=well, status="ok", reason=notes.get("reason"),
                                  before_date=dates[0], after_date=dates[1], change=change,
                                  computed_rates=notes.get("computed_rates", ()),
                                  diagnostics=notes.get("diagnostics", ())))
        except WellkitError as error:
            rows.append(_ChangeRow(well=well, status=error.code, reason=str(error),
                                  before_date=dates[0], after_date=dates[1], change=None))
    return tuple(rows)


def _explain_latest(wells: Mapping[str, Sequence[PumpedWellTest]], *, as_of: date,
                   min_days: int, max_days: int, maximum_test_age_days: int,
                   balance_tolerance: float,
                   relative_errors: Mapping[str, float],
                   compute_missing_rates: bool = False) -> tuple[_ChangeRow, ...]:
    """The change behind the latest test of each well, one row per well.

    ``after`` is the latest valid test with an oil rate up to ``as_of``, at most
    ``maximum_test_age_days`` old; ``before`` the latest earlier valid test with an oil rate
    from ``min_days`` to ``max_days`` before it. ``pumped_test.by_well`` makes ``wells`` from a
    table. The pair is not moved to another test when it lacks a value: its row says which.
    Blank rates are computed only with ``compute_missing_rates``, and then named in
    ``computed_rates``. A test passed over for a blank oil rate is named in ``reason``.
    """
    _wells(wells)
    _date(as_of, "as_of")
    _whole_days(min_days, "min_days", 1)
    _whole_days(max_days, "max_days", 1)
    _whole_days(maximum_test_age_days, "maximum_test_age_days")
    if max_days < min_days:
        raise _rejection("invalid_option", "max_days", "max_days must be at least min_days")

    def one(tests, dates, notes):
        dated = [t for t in _tests(tests, "wells") if t.valid and t.date is not None
                 and t.date <= as_of]
        usable = [t for t in dated
                  if read_rates(t, compute_missing_rates).oil_rate_stb_day is not None]
        resolved = one_per_date(usable)
        usable = [test for test, _ in resolved]
        conflicted = {test.date for test, differs in resolved if differs}
        blank = [] if compute_missing_rates else sorted(
            t.date for t in dated if computable(t, "oil_rate_stb_day"))

        unbased = sorted(t.date for t in dated if basis_missing(t, "oil_rate_stb_day"))

        def refuse_unbased(since):
            late = [d for d in unbased if since is None or d > since]
            if late:
                raise _rejection("unknown_water_cut_basis", "wells",
                                 basis_reason(f"the test of {late[-1]}"))

        def passed_over(since):
            late = [d for d in blank if since is None or d > since]
            return late and blank_reason(f"the test of {late[-1]}", ("oil_rate_stb_day",))
        if not usable or (as_of - usable[-1].date).days > maximum_test_age_days:
            refuse_unbased(usable[-1].date if usable else None)
            if note := passed_over(usable[-1].date if usable else None):
                raise _rejection("rate_computable_not_reported", "wells", note)
            raise _rejection("no_recent_test", "wells", "no valid test with an oil rate in the "
                             f"{maximum_test_age_days} days up to {as_of}")
        after = usable[-1]
        dates[1] = after.date
        if after.date in conflicted:
            raise _rejection("conflicting_tests", "wells", conflict_reason(after.date))
        earlier = [t for t in usable if min_days <= (after.date - t.date).days <= max_days]
        if not earlier:
            refuse_unbased(None)
            if note := passed_over(None):
                raise _rejection("rate_computable_not_reported", "wells", note)
            raise _rejection("no_earlier_test", "wells", "no valid test with an oil rate from "
                             f"{min_days} to {max_days} days before {after.date}")
        dates[0] = earlier[-1].date
        if earlier[-1].date in conflicted:
            raise _rejection("conflicting_tests", "wells", conflict_reason(earlier[-1].date))
        chosen = (earlier[-1], after)
        if note := passed_over(earlier[-1].date):
            notes["reason"] = note
        errors = relative_errors
        recorded = sum(test.uptime_fraction is not None for test in chosen)
        if recorded < 2:
            notes["diagnostics"] = (
                ("uptime_in_one_test_only",) if recorded else ("downtime_not_seen",))
            chosen = tuple(replace(test, uptime_fraction=None) for test in chosen)
            if isinstance(errors, Mapping):
                errors = {k: v for k, v in errors.items() if k != "uptime_fraction"}
        pair = tuple(rate_state(test, balance_tolerance=balance_tolerance,
                                compute_missing_rates=compute_missing_rates)
                     for test in chosen)
        notes["computed_rates"] = tuple(
            name for name in ("oil_rate_stb_day", *_USED_RATES)
            if any(name in read_rates(t, compute_missing_rates).filled for t in chosen))
        return explain_change(*pair, relative_errors=errors)

    return _rows(wells, one)


def relative_errors(repeatability: Sequence[Repeatability], *, speed: float,
                    displacement: float) -> dict[str, float]:
    """The ``relative_errors`` of ``explain_change`` from ``quality.repeatability``.

    Rates and water fraction come from your close tests. ``speed`` and ``displacement`` (the
    pump constant) repeat from test to test, so tests cannot show their error: declare them. A
    quantity without enough pairs is refused, not filled in.
    """
    found = {row.quantity: row.relative_error for row in
             _iterable(repeatability, "repeatability", code="invalid_error")
             if type(row) is Repeatability}
    result = {
        "displacement_bbl_day_per_rpm": _number(displacement, "invalid_error", "displacement",
                                                "fraction", minimum=0, maximum=1),
        "speed_rpm": _number(speed, "invalid_error", "speed", "fraction", minimum=0, maximum=1)}
    for name, quantity in (("liquid_with_diluent_stb_day", "liquid_with_diluent"),
                           ("water_fraction", "water_fraction"),
                           ("diluent_rate_stb_day", "diluent")):
        if found.get(quantity) is None:
            raise _rejection("too_few_pairs", "repeatability",
                             f"no estimate of {quantity}: give 10 close pairs, or declare the "
                             "error yourself")
        result[name] = min(found[quantity], 1.0)
    return result


_public(__name__)
