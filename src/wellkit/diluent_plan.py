"""Diluent of several wells, by volume: what each needs for a target gravity, against its injection.

``diluent_balance`` compares the diluent injected into each well with what
``wellkit.diluent.diluent_for_api`` asks for. ``share_diluent`` splits a declared total in
proportion to those needs. Every gravity in a result is predicted from the inputs, never
measured. Volumes only: no prices, no extra oil from more diluent, no optimisation.
"""
from collections.abc import Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date

from . import diluent as _diluent
from ._boundary import public as _public
from ._errors import WellkitError
from ._kernels.diluent_plan import pool_density, proportional_shares
from ._validation import _iterable
from .diluent import VolumeMethod
from .pumped_test import PumpedWellTest, _tests, _whole_days, _wells
from .well import _date, _number, _rejection
from ._kernels.pumped_test import (basis_missing, basis_reason, blank_reason, computable,
                                   conflict_reason, one_per_date, read_rates)

__stability__ = "stable"

__all__ = [
    "WellDiluent", "WellDiluentBalance", "DiluentBalance", "diluent_balance",
    "WellDiluentShare", "DiluentShare", "share_diluent",
]

_MOST_STB_D = 1e12


def _volume(value, field: str, *, above: float | None = None,
            minimum: float | None = None) -> float:
    return _number(value, "invalid_rate", field, "stb/d", above=above, minimum=minimum,
                   maximum=_MOST_STB_D)


def _gravity(value, field: str) -> float:
    return _number(value, "invalid_gravity", field, "degAPI", minimum=0, maximum=150)


@dataclass(frozen=True, kw_only=True)
class WellDiluent:
    """One well over one period, volumes at 60 F.

    ``crude_stb_d`` is the crude without diluent, water or sediment, for example
    ``diluent.net_crude(...).net_crude_stb_d``. ``crude_api`` is the gravity of that crude
    without diluent, and ``diluent_api`` that of the diluent this well receives.
    ``diluent_stb_d`` is the injected diluent; None says it is unknown, which
    ``share_diluent`` accepts and ``diluent_balance`` refuses.
    """

    well: str
    crude_stb_d: float
    crude_api: float
    diluent_api: float
    diluent_stb_d: float | None

    def __post_init__(self):
        if type(self.well) is not str or not self.well.strip():
            raise _rejection("invalid_well", "well", "well must be a name with some text")
        _volume(self.crude_stb_d, "crude_stb_d", above=0)
        for field in ("crude_api", "diluent_api"):
            if getattr(self, field) is None:
                raise _rejection("missing_gravity", field,
                                 f"{field} is unknown, so the diluent need is unknown",
                                 unit="degAPI")
        crude = _gravity(self.crude_api, "crude_api")
        light = _gravity(self.diluent_api, "diluent_api")
        if light <= crude:
            raise _rejection("diluent_not_lighter", "diluent_api",
                             f"the diluent, {light} degAPI, must be lighter than the crude, "
                             f"{crude} degAPI", value=light, unit="degAPI", limit=crude)
        if self.diluent_stb_d is not None:
            _volume(self.diluent_stb_d, "diluent_stb_d", minimum=0)


@dataclass(frozen=True, kw_only=True)
class WellDiluentBalance:
    """One well. ``difference_stb_d`` is injected minus needed: positive is more than needed."""

    well: str
    needed_diluent_stb_d: float
    injected_diluent_stb_d: float
    difference_stb_d: float
    needed_diluent_per_crude: float
    injected_blend_api: float
    diagnostics: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class DiluentBalance:
    """The wells in the order given, and their sums.

    ``excess_stb_d`` adds the wells above their need and ``shortfall_stb_d`` those below, so
    that they do not cancel unseen; ``difference_stb_d`` is excess minus shortfall.
    ``pool_blend_api`` is that of all the wells' blends mixed, at the injected diluent.
    """

    wells: tuple[WellDiluentBalance, ...]
    crude_stb_d: float
    needed_diluent_stb_d: float
    injected_diluent_stb_d: float
    difference_stb_d: float
    excess_stb_d: float
    shortfall_stb_d: float
    pool_blend_api: float
    target_api: float
    volume_method: VolumeMethod
    diagnostics: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class WellDiluentShare:
    """One well's part of the declared total."""

    well: str
    needed_diluent_stb_d: float
    shared_diluent_stb_d: float
    shared_blend_api: float
    diagnostics: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class DiluentShare:
    """A declared total split in proportion to need. ``share_of_need`` is total over need."""

    wells: tuple[WellDiluentShare, ...]
    total_diluent_stb_d: float
    needed_diluent_stb_d: float
    share_of_need: float
    pool_blend_api: float
    target_api: float
    volume_method: VolumeMethod
    diagnostics: tuple[str, ...]


@contextmanager
def _naming_well(index: int, well: str):
    """Say which well a refusal is about. The code and field do not change."""
    try:
        yield
    except WellkitError as error:
        error.args = (f"{error.args[0]} (wells[{index}], well {well!r})", *error.args[1:])
        error.context = {**(error.context or {}), "well_index": index, "well": well}
        raise


def _rows(wells) -> tuple[WellDiluent, ...]:
    rows = tuple(_iterable(wells, "wells", code="invalid_wells"))
    if not rows or any(type(row) is not WellDiluent for row in rows):
        raise _rejection("invalid_wells", "wells", "wells must hold at least one WellDiluent")
    seen = set()
    for row in rows:
        if row.well in seen:
            raise _rejection("duplicate_well", "wells", f"well {row.well!r} is given twice",
                             value=row.well)
        seen.add(row.well)
    return rows


def _need(row: WellDiluent, target_api: float, volume_method) -> float:
    """Volume of diluent per volume of crude; 0 for a crude already at or above the target."""
    if target_api >= row.diluent_api:
        raise _rejection("target_unreachable", "target_api",
                         f"target_api must be below that of the diluent, {row.diluent_api}, "
                         f"got {target_api}", value=target_api, unit="degAPI",
                         limit=float(row.diluent_api))
    # Checks the method and, for api_12_3, its data range, even when no diluent is needed.
    _diluent.blend_density(
        crude_api=row.crude_api, diluent_api=row.diluent_api, diluent_fraction=0,
        fraction_basis="volume", volume_method=volume_method)
    if target_api <= row.crude_api:
        return 0.0
    return _diluent.diluent_for_api(
        crude_api=row.crude_api, diluent_api=row.diluent_api, target_api=target_api,
        volume_method=volume_method).diluent_per_crude


def _needs(rows, target_api, volume_method) -> list[float]:
    needs = []
    for index, row in enumerate(rows):
        with _naming_well(index, row.well):
            needs.append(_need(row, target_api, volume_method))
    return needs


def _blend_apis(rows, diluents: list[float], volume_method) -> tuple[list[float], float]:
    """Gravity of each well's blend with these diluent rates, and of the blends mixed."""
    apis, densities, masses = [], [], []
    for row, rate in zip(rows, diluents):
        blend = _diluent.blend_density(
            crude_api=row.crude_api, diluent_api=row.diluent_api,
            diluent_fraction=rate / (row.crude_stb_d + rate), fraction_basis="volume",
            volume_method=volume_method)
        apis.append(blend.blend_api)
        densities.append(_diluent._to_kg_m3(blend.blend_api))
        masses.append(row.crude_stb_d * _diluent._to_kg_m3(row.crude_api)
                      + rate * _diluent._to_kg_m3(row.diluent_api))
    return apis, _diluent._to_api(pool_density(densities, masses))


def _flags(volume_method) -> tuple[str, ...]:
    ignored = ("shrinkage_ignored",) if volume_method == "ideal" else ()
    return ("predicted_not_measured",) + ignored


def _above(row, target_api) -> tuple[str, ...]:
    return ("already_above_target",) if row.crude_api > target_api else ()


def diluent_balance(wells: tuple[WellDiluent, ...], *, target_api: float,
                    volume_method: VolumeMethod) -> DiluentBalance:
    """Diluent needed, injected and the difference, per well and in total.

    The need of a well is its crude times ``diluent_for_api(...).diluent_per_crude``; a crude
    already at or above ``target_api`` needs none. ``volume_method`` is that of
    ``wellkit.diluent``: ``"api_12_3"`` refuses crude below 13 degAPI, and ``"ideal"`` ignores
    the shrinkage, which asks for slightly too little diluent.

    A difference is only as good as the inputs: a small error in ``crude_api`` moves the need a
    lot. A blend gravity that a meter derived from its own diluent figure does not check it.
    """
    rows = _rows(wells)
    target = _gravity(target_api, "target_api")
    for index, row in enumerate(rows):
        if row.diluent_stb_d is None:
            with _naming_well(index, row.well):
                raise _rejection("missing_diluent", "diluent_stb_d",
                                 "diluent_stb_d is unknown; pass 0 only if none was injected",
                                 unit="stb/d")
    needs = [ratio * row.crude_stb_d
             for ratio, row in zip(_needs(rows, target, volume_method), rows)]
    injected = [float(row.diluent_stb_d) for row in rows]
    apis, pool = _blend_apis(rows, injected, volume_method)
    differences = [given - need for given, need in zip(injected, needs)]
    excess = sum(value for value in differences if value > 0)
    shortfall = -sum(value for value in differences if value < 0)
    return DiluentBalance(
        wells=tuple(WellDiluentBalance(
            well=row.well, needed_diluent_stb_d=need, injected_diluent_stb_d=given,
            difference_stb_d=difference, needed_diluent_per_crude=need / row.crude_stb_d,
            injected_blend_api=api, diagnostics=_above(row, target))
            for row, need, given, difference, api
            in zip(rows, needs, injected, differences, apis)),
        crude_stb_d=float(sum(row.crude_stb_d for row in rows)),
        needed_diluent_stb_d=sum(needs), injected_diluent_stb_d=sum(injected),
        difference_stb_d=excess - shortfall, excess_stb_d=float(excess),
        shortfall_stb_d=float(shortfall), pool_blend_api=pool, target_api=target,
        volume_method=volume_method, diagnostics=_flags(volume_method))


def share_diluent(wells: tuple[WellDiluent, ...], *, total_diluent_stb_d: float,
                  target_api: float, volume_method: VolumeMethod) -> DiluentShare:
    """Split a declared total of diluent in proportion to what each well needs.

    Each well gets ``total * need / sum of needs``, so all get the same share of their need;
    the total may be above or below that sum. It is one stated rule, not the best use of the
    diluent. ``diluent_stb_d`` of the wells is not used.
    """
    rows = _rows(wells)
    target = _gravity(target_api, "target_api")
    total = _volume(total_diluent_stb_d, "total_diluent_stb_d", minimum=0)
    needs = [ratio * row.crude_stb_d
             for ratio, row in zip(_needs(rows, target, volume_method), rows)]
    whole = sum(needs)
    if not whole > 0:
        raise _rejection("no_diluent_needed", "target_api",
                         "no well needs diluent for this target, so there is no proportion to "
                         "share by", value=target, unit="degAPI")
    shares = proportional_shares(needs, total)
    apis, pool = _blend_apis(rows, shares, volume_method)
    return DiluentShare(
        wells=tuple(WellDiluentShare(
            well=row.well, needed_diluent_stb_d=need, shared_diluent_stb_d=share,
            shared_blend_api=api, diagnostics=_above(row, target))
            for row, need, share, api in zip(rows, needs, shares, apis)),
        total_diluent_stb_d=total, needed_diluent_stb_d=whole, share_of_need=total / whole,
        pool_blend_api=pool, target_api=target, volume_method=volume_method,
        diagnostics=_flags(volume_method))


@dataclass(frozen=True, kw_only=True)
class _WellDiluentRow:
    """One well made from its latest test, or why it cannot be."""

    well: str
    status: str
    reason: str | None
    test_date: date | None
    well_diluent: WellDiluent | None
    computed_rates: tuple[str, ...] = ()


def _well_diluents(wells: Mapping[str, Sequence[PumpedWellTest]], *, crude_api: float,
                  diluent_api: float, as_of: date,
                  maximum_test_age_days: int,
                  compute_missing_rates: bool = False) -> tuple[_WellDiluentRow, ...]:
    """Each well of a table for ``diluent_balance`` or ``share_diluent``, one row each.

    The crude is the oil rate and the diluent the diluent rate of the latest valid test with an
    oil rate up to ``as_of``. A test without a diluent rate gives None, not 0. The gravities
    are yours and the same for all wells; to differ by well, make the ``WellDiluent`` yourself
    or group the wells. ``pumped_test.by_well`` makes ``wells`` from a table. Blank rates are
    computed only with ``compute_missing_rates``, and then named in ``computed_rates``.
    """
    _wells(wells)
    _date(as_of, "as_of")
    _whole_days(maximum_test_age_days, "maximum_test_age_days")
    crude, light = _gravity(crude_api, "crude_api"), _gravity(diluent_api, "diluent_api")
    rows = []
    for well in sorted(wells):
        used, note = None, None
        try:
            dated = [t for t in _tests(wells[well], "wells") if t.valid and t.date is not None
                     and t.date <= as_of]
            tests = [t for t in dated
                     if read_rates(t, compute_missing_rates).oil_rate_stb_day is not None]
            test, differs = (one_per_date(tests) or [(None, False)])[-1]
            blank = [t.date for t in dated if (test is None or t.date > test.date)
                     and not compute_missing_rates and computable(t, "oil_rate_stb_day")]
            if blank:
                note = blank_reason(f"the test of {max(blank)}", ("oil_rate_stb_day",))
            unbased = [t.date for t in dated if (test is None or t.date > test.date)
                       and basis_missing(t, "oil_rate_stb_day")]
            if unbased:
                note = basis_reason(f"the test of {max(unbased)}")
            if test is None or (as_of - test.date).days > maximum_test_age_days:
                if unbased:
                    raise _rejection("unknown_water_cut_basis", "wells", note)
                if blank:
                    raise _rejection("rate_computable_not_reported", "wells", note)
                raise _rejection("no_recent_test", "wells", "no valid test with an oil rate in "
                                 f"the {maximum_test_age_days} days up to {as_of}")
            used, rates = test.date, read_rates(test, compute_missing_rates)
            if differs:
                raise _rejection("conflicting_tests", "wells", conflict_reason(used))
            if rates.diluent_rate_stb_day is None and computable(test, "diluent_rate_stb_day"):
                raise _rejection("rate_computable_not_reported", "wells", blank_reason(f"the test of {used}",
                                                                  ("diluent_rate_stb_day",)))
            made = WellDiluent(well=well, crude_stb_d=rates.oil_rate_stb_day, crude_api=crude,
                               diluent_api=light, diluent_stb_d=rates.diluent_rate_stb_day)
            rows.append(_WellDiluentRow(
                well=well, status="ok", reason=note, test_date=used, well_diluent=made,
                computed_rates=tuple(n for n in ("oil_rate_stb_day", "diluent_rate_stb_day")
                                     if n in rates.filled)))
        except WellkitError as error:
            rows.append(_WellDiluentRow(well=well, status=error.code, reason=str(error),
                                       test_date=used, well_diluent=None))
    return tuple(rows)


_public(__name__)
