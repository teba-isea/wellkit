"""The record of one test of a pumped well, and what can be derived from what it reports."""

from dataclasses import dataclass, fields, replace
from datetime import date as Day
from datetime import datetime
from math import isfinite
from numbers import Real
from typing import Literal

from .._errors import WellkitError
from .._validation import shown

DiluentInjection = Literal["below_pump", "above_pump"]
PressureBasis = Literal["gauge", "absolute"]
WaterCutBasis = Literal["without_diluent", "with_diluent"]

PRESSURES = ("intake_pressure_psi", "pump_discharge_pressure_psi", "reservoir_pressure_psi",
             "casing_pressure_psi", "wellhead_pressure_psi")
_NOT_NUMBERS = ("well", "date", "diluent_injection", "pressure_basis", "water_cut_basis", "valid")


def _refuse(message: str, code: str, field: str):
    raise WellkitError(message, code=code, field=field)


def _is_finite(value):
    try:
        return isfinite(value)
    except OverflowError:
        return False


@dataclass(frozen=True)
class Rates:
    """Surface rates of one test, stock barrels per day, None where neither read nor derivable.

    ``filled`` names the rates computed from other values; every other one is as reported.
    """

    oil_rate_stb_day: float | None
    water_rate_stb_day: float | None
    diluent_rate_stb_day: float | None
    liquid_without_diluent_stb_day: float | None
    liquid_with_diluent_stb_day: float | None
    filled: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class PumpedWellTest:
    """One test of a pumped well, as reported. Every value may be missing (None).

    Rates are stock-tank barrels per day. ``liquid_without_diluent_stb_day`` is oil plus water;
    ``liquid_with_diluent_stb_day`` is that plus the injected diluent, which is what a test at
    surface meters. ``water_cut`` is a fraction and ``water_cut_basis`` says over what:
    ``"without_diluent"`` water over oil plus water, ``"with_diluent"`` water over everything at
    surface, diluent included. None says it is not recorded: the balance check then reads it
    without diluent, and no rate is computed from it unless the diluent is 0.
    ``diluent_injection`` says where the diluent enters: ``"below_pump"`` it goes through the
    pump, ``"above_pump"`` it joins the stream after it, None it is not recorded.
    ``displacement_bbl_day_per_rpm`` is the pump constant of the pump in the well on that date
    and ``volumetric_efficiency`` the reported fraction. ``uptime_fraction`` is the share of
    calendar time the well produced in the period the test stands for. All pressures share ``pressure_basis``,
    which is required with any of them. ``valid`` is your acceptance of the test.

    A number must be finite. Contradictions and impossible values are kept as reported:
    ``balance_failures`` and ``quality.check_tests`` name them, and nothing repairs them.
    """

    well: str | None = None
    date: Day | None = None
    oil_rate_stb_day: float | None = None
    water_rate_stb_day: float | None = None
    diluent_rate_stb_day: float | None = None
    diluent_injection: DiluentInjection | None = None
    liquid_without_diluent_stb_day: float | None = None
    liquid_with_diluent_stb_day: float | None = None
    water_cut: float | None = None
    water_cut_basis: WaterCutBasis | None = None
    gas_rate_mscf_day: float | None = None
    gor_scf_stb: float | None = None
    speed_rpm: float | None = None
    displacement_bbl_day_per_rpm: float | None = None
    volumetric_efficiency: float | None = None
    intake_pressure_psi: float | None = None
    pump_discharge_pressure_psi: float | None = None
    reservoir_pressure_psi: float | None = None
    casing_pressure_psi: float | None = None
    wellhead_pressure_psi: float | None = None
    pressure_basis: PressureBasis | None = None
    uptime_fraction: float | None = None
    valid: bool = True

    def __post_init__(self):
        if self.well is not None and (type(self.well) is not str or not self.well):
            _refuse(f"well must be a non-empty name or None, got {shown(self.well)}",
                    "invalid_well", "well")
        if self.date is not None and (not isinstance(self.date, Day)
                                      or isinstance(self.date, datetime)):
            _refuse(f"date must be a datetime.date or None, got {shown(self.date)}",
                    "invalid_tests", "date")
        for item in fields(self):
            value = getattr(self, item.name)
            if item.name in _NOT_NUMBERS or value is None:
                continue
            if isinstance(value, bool) or not isinstance(value, Real) or not _is_finite(value):
                _refuse(f"{item.name} must be a finite number or None, got {shown(value)}",
                        "invalid_tests", item.name)
        if self.diluent_injection not in (None, "below_pump", "above_pump"):
            _refuse("diluent_injection must be 'below_pump', 'above_pump' or None when it is not "
                    "recorded", "invalid_option", "diluent_injection")
        if self.pressure_basis not in (None, "gauge", "absolute"):
            _refuse("pressure_basis must be 'gauge' or 'absolute'", "invalid_option",
                    "pressure_basis")
        if self.water_cut_basis not in (None, "without_diluent", "with_diluent"):
            _refuse("water_cut_basis must be 'without_diluent', 'with_diluent' or None when it is "
                    "not recorded", "invalid_option", "water_cut_basis")
        if self.pressure_basis is None:
            for name in PRESSURES:
                if getattr(self, name) is not None:
                    _refuse(f"{name} needs pressure_basis, 'gauge' or 'absolute'",
                            "unknown_pressure_basis", "pressure_basis")
        if type(self.valid) is not bool:
            _refuse("valid must be a boolean", "invalid_option", "valid")

    def rates(self) -> Rates:
        """The rates as reported, with a missing one filled from the others when they suffice.

        Without both oil and water, a water cut from 0 to 1 gives them when its basis is known.

        A reported value is never replaced, even when it disagrees with the others.
        """
        oil, water = self.oil_rate_stb_day, self.water_rate_stb_day
        diluent = self.diluent_rate_stb_day
        without = self.liquid_without_diluent_stb_day
        with_ = self.liquid_with_diluent_stb_day
        if without is None and with_ is not None and diluent is not None:
            without = with_ - diluent
        if without is None and oil is not None and water is not None:
            without = oil + water
        if water is None and without is not None and oil is not None:
            water = without - oil
        if oil is None and without is not None and water is not None:
            oil = without - water
        if with_ is None and without is not None and diluent is not None:
            with_ = without + diluent
        if diluent is None and with_ is not None and without is not None:
            diluent = with_ - without
        cut = self.water_cut
        if oil is None and water is None and without is not None and cut is not None \
                and 0 <= cut <= 1:
            basis = self.water_cut_basis or ("without_diluent" if diluent == 0 else None)
            total = {"without_diluent": without, "with_diluent": with_, None: None}[basis]
            if total is not None and total * cut <= without:
                water = total * cut
                oil = without - water
        values = dict(oil_rate_stb_day=oil, water_rate_stb_day=water,
                      diluent_rate_stb_day=diluent, liquid_without_diluent_stb_day=without,
                      liquid_with_diluent_stb_day=with_)
        return Rates(**values, filled=tuple(
            name for name, value in values.items()
            if value is not None and getattr(self, name) is None))

    def identities(self):
        """(code, field, expected value, what it should equal) for each rule that can be checked."""
        oil, water = self.oil_rate_stb_day, self.water_rate_stb_day
        without = self.liquid_without_diluent_stb_day
        diluent, with_ = self.diluent_rate_stb_day, self.liquid_with_diluent_stb_day
        if None not in (oil, water, without):
            yield ("liquid_balance", "liquid_without_diluent_stb_day", float(oil + water),
                   "oil + water")
        formation = without if without is not None else (
            None if oil is None or water is None else oil + water)
        if None not in (formation, diluent, with_):
            yield ("diluent_balance", "liquid_with_diluent_stb_day", float(formation + diluent),
                   "liquid without diluent + diluent")
        if self.water_cut_basis == "with_diluent":
            total = with_ if with_ is not None else (
                None if formation is None or diluent is None else formation + diluent)
            terms = "water / liquid with diluent"
        else:
            total, terms = formation, "water / liquid without diluent"
        if None not in (water, self.water_cut) and total:
            yield ("water_cut_mismatch", "water_cut", water / total, terms)
        if None not in (self.gas_rate_mscf_day, oil, self.gor_scf_stb) and oil:
            yield ("gas_ratio_mismatch", "gor_scf_stb",
                   1000.0 * self.gas_rate_mscf_day / oil, "1000 gas / oil")

    def balance_failures(self, tolerance: float) -> tuple[str, ...]:
        """Codes of the identities that differ by more than ``tolerance``, a relative fraction."""
        if isinstance(tolerance, bool) or not isinstance(tolerance, Real) \
                or not 0 <= tolerance < 1:
            _refuse(f"tolerance must be a fraction from 0 to below 1, got {shown(tolerance)}",
                    "invalid_tolerance", "tolerance")
        return tuple(code for code, name, expected, _ in self.identities()
                     if abs(getattr(self, name) - expected)
                     > tolerance * max(abs(getattr(self, name)), abs(expected)))


def read_rates(test, compute_missing_rates: bool) -> Rates:
    """The rates an operation may use: as reported, or ``test.rates()`` when the caller allows."""
    if type(compute_missing_rates) is not bool:
        _refuse("compute_missing_rates must be a boolean", "invalid_option",
                "compute_missing_rates")
    if compute_missing_rates:
        return test.rates()
    return Rates(test.oil_rate_stb_day, test.water_rate_stb_day, test.diluent_rate_stb_day,
                 test.liquid_without_diluent_stb_day, test.liquid_with_diluent_stb_day, ())


def computable(test, *names: str) -> tuple[str, ...]:
    """Those of ``names`` that the test leaves blank and its other rates would give."""
    filled = test.rates().filled
    return tuple(name for name in names if name in filled)


def one_per_date(records, key=lambda record: record) -> list:
    """(record, conflicted) for each date of one well's records, in date order.

    Valid records of a date stand over rejected ones. ``conflicted`` says that those left still
    differ in ``key``. The record chosen does not depend on the order given.
    """
    days: dict = {}
    for record in records:
        days.setdefault(record.date, []).append(record)
    found = []
    for day in sorted(days):
        kept = [r for r in days[day] if r.valid] or days[day]
        found.append((min(kept, key=repr), len({key(r) for r in kept}) > 1))
    return found


def conflict_reason(day) -> str:
    return (f"two different records of this well are dated {day}; keep one, or mark the one you "
            "reject valid=False")


def basis_missing(test, *names: str) -> bool:
    """Whether one of ``names`` is blank only because the basis of the water cut is not recorded."""
    if test.water_cut_basis is not None:
        return False
    known, assumed = test.rates(), replace(test, water_cut_basis="without_diluent").rates()
    return any(getattr(known, name) is None and getattr(assumed, name) is not None
               for name in names)


def basis_reason(subject: str) -> str:
    return (f"{subject} has a water cut whose basis is not recorded, and the diluent makes it "
            "change the oil: set water_cut_basis to 'without_diluent' (water over oil plus water) "
            "or 'with_diluent' (water over all the liquid at surface)")


def blank_reason(subject: str, names) -> str:
    return (f"{subject} does not report {', '.join(dict.fromkeys(names))}; it can be computed "
            "from the other rates with compute_missing_rates=True")
