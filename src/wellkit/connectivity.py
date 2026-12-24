"""Which injectors support which producers, from rate histories: the producer-based
capacitance-resistance model (CRM)."""
from dataclasses import dataclass
from math import isfinite

import numpy as np

from ._errors import WellkitError
from ._kernels.connectivity import Producer as _Fit
from ._kernels.connectivity import joint_fit, limits, responses, tau_grid
from ._validation import shown as _shown
from ._warnings import _warn_on_experimental_exports

__stability__ = "experimental"

__all__ = ["Injector", "Producer", "PairConnectivity", "ProducerFit", "HoldoutError",
           "ConnectivityFit", "fit_connectivity"]

_MAX_PERIODS = 1200
_MAX_WELLS = 64
_MAX_PAIRS = 400                # shapes up to 64 by 6 and 6 by 64 were timed
_STEADY_VARIATION = 0.01       # standard deviation over mean of an injection rate
_MAX_INFLATION = 10.0          # variance inflation factor between lagged injection rates
_MAX_WIDTH = 0.3               # widest 95 % interval that still gets a value
_PERIODS_PER_PARAMETER = 4     # Holanda et al. (2018), Eq. 28
_TAUS_OF_HISTORY = 3           # a step reaches 95 % of its response after 3 tau
_SLOW_RESPONSE_PERIODS = 3     # upper limit of tau; above it limits failed in simulation


@dataclass(frozen=True, kw_only=True)
class Injector:
    """Water injected in each period, as an average rate at reservoir conditions.

    0 means the well did not inject. Coordinates serve only the distance comparison.
    """

    name: str
    water_rm3_per_day: tuple[float, ...]
    x_m: float | None = None
    y_m: float | None = None


@dataclass(frozen=True, kw_only=True)
class Producer:
    """Liquid (oil plus water) produced in each period, as an average rate at reservoir
    conditions over the calendar days of the period.

    None marks a month with no measurement while the well was on. 0 means the well was off.
    """

    name: str
    liquid_rm3_per_day: tuple[float | None, ...]
    x_m: float | None = None
    y_m: float | None = None


@dataclass(frozen=True, kw_only=True)
class PairConnectivity:
    """Share of one injector's water that supports one producer.

    ``connectivity`` is None when the data do not support a value; ``reasons`` says why.
    A value can also come with the reason ``slow_response``: it is then an estimate that the
    data do not bound, and its limits are 0 and 1. On a simulated homogeneous field with 2 %
    noise such a value was more than 0.1 from the truth in 12.1 % of cases at 5 times the
    reference storage with 36 months, and in up to 41 % in slower fields; on a field with two
    high-permeability streaks, 20 % to 40 % at 5 times, on a handful of values. A marked value
    suggests where to look. It is not a basis for changing an injection rate. Do not rank or
    add it with unmarked values as if it were as good.

    ``lower`` and ``upper`` are profile-likelihood limits, given also when there is no value.
    They are 0 and 1 for an injector whose rate hardly changed and for a slow response.
    Their 95 % level is nominal: on simulated fields they contained the truth for 85 % to
    100 % of the returned values that had limits, and they leave out the error of the model.
    """

    injector: str
    producer: str
    connectivity: float | None
    lower: float
    upper: float
    reasons: tuple[str, ...]


@dataclass(frozen=True, kw_only=True)
class ProducerFit:
    """Time constant, rate at the start of the history and match of one producer."""

    producer: str
    time_constant_days: float
    time_constant_lower_days: float
    time_constant_upper_days: float
    initial_rate_rm3_per_day: float
    rmse_rm3_per_day: float
    fitted_rm3_per_day: tuple[float, ...]


@dataclass(frozen=True, kw_only=True)
class HoldoutError:
    """Root mean square errors on the months held out of the fit.

    ``model_rmse_rm3_per_day`` and ``distance_rmse_rm3_per_day`` are computed with the
    injection really made in those months; a forecast needs an injection plan instead.
    ``distance_rmse_rm3_per_day`` is None when any well lacks coordinates, and then
    ``distance_reason`` is ``"missing_coordinates"``.
    """

    producer: str
    periods: int
    model_rmse_rm3_per_day: float
    last_rate_rmse_rm3_per_day: float
    distance_rmse_rm3_per_day: float | None
    distance_reason: str | None
    predicted_rm3_per_day: tuple[float, ...]


@dataclass(frozen=True, kw_only=True)
class ConnectivityFit:
    """Every injector-producer pair, every producer and the held-out comparison.

    ``pairs`` are in the order of the producers, then of the injectors. They are not ranked,
    and no total of connectivities is given.

    ``diagnostics`` always holds ``"bottomhole_pressure_not_checked"``: the model assumes
    constant producer bottomhole pressures, takes no pressure or pump speed data, and
    cannot tell from the rates that they changed. A change biases the connectivities.
    """

    pairs: tuple[PairConnectivity, ...]
    producers: tuple[ProducerFit, ...]
    holdout: tuple[HoldoutError, ...] | None
    fitted_periods: int
    diagnostics: tuple[str, ...]


def _rejection(code: str, message: str, field: str, **context) -> WellkitError:
    return WellkitError(f"{code}: {message}", code=code, field=field, context=context or None)


def _number(value, code: str, field: str, unit: str, *, minimum: float | None = None,
            positive: bool = False) -> float:
    if type(value) in (int, float) and -1e100 < value < 1e100 and isfinite(value):
        if not (positive and value <= 0) and not (minimum is not None and value < minimum):
            return float(value)
    requirement = "> 0" if positive else ">= 0" if minimum == 0 else "of any sign"
    raise _rejection(code, f"{field} must be a finite number {requirement} in {unit}, got "
                     f"{_shown(value)}", field, value=_shown(value), unit=unit, limit=requirement)


def _sequence(value, code: str, field: str, expected: str) -> tuple:
    if isinstance(value, (str, bytes)):
        raise _rejection(code, f"{field} must be {expected}, got a string", field)
    try:
        return tuple(value)
    except TypeError:
        raise _rejection(code, f"{field} must be {expected}, got {_shown(value)}", field) from None


def _wells(wells, record: type, field: str, periods: int):
    items = _sequence(wells, "invalid_well", field, f"a sequence of {record.__name__}")
    if not 1 <= len(items) <= _MAX_WELLS:
        raise _rejection("invalid_well", f"{field} needs 1 to {_MAX_WELLS} wells, got {len(items)}",
                         field, value=len(items), limit=_MAX_WELLS)
    rate_name = "water_rm3_per_day" if record is Injector else "liquid_rm3_per_day"
    names, columns, positions = [], [], []
    for index, well in enumerate(items):
        label = f"{field}[{index}]"
        if type(well) is not record:
            raise _rejection("invalid_well", f"{label} must be of type {record.__name__}, got "
                             f"{type(well).__name__}", label)
        if type(well.name) is not str or not well.name:
            raise _rejection("invalid_well", f"{label}.name must be a non-empty string",
                             f"{label}.name")
        if well.name in names:
            raise _rejection("duplicate_well", f"{field} repeats the name {_shown(well.name)}",
                             f"{label}.name", value=well.name)
        names.append(well.name)
        rates = _sequence(getattr(well, rate_name), "invalid_rate", f"{label}.{rate_name}",
                          "a sequence of rates")
        if len(rates) != periods:
            raise _rejection("length_mismatch", f"{label}.{rate_name} has {len(rates)} values for "
                             f"{periods} periods", f"{label}.{rate_name}", value=len(rates),
                             limit=periods)
        column = []
        for k, rate in enumerate(rates):
            place = f"{label}.{rate_name}[{k}]"
            if rate is None and record is Injector:
                raise _rejection("injection_gap", f"{place} is missing; the model needs every "
                                 "injection rate (0 if the well did not inject)", place)
            column.append(np.nan if rate is None else
                          _number(rate, "invalid_rate", place, "rm3/d", minimum=0))
        columns.append(column)
        xy = (well.x_m, well.y_m)
        positions.append(None if None in xy else tuple(
            _number(v, "invalid_coordinate", f"{label}.{axis}", "m")
            for v, axis in zip(xy, ("x_m", "y_m"))))
    return names, np.array(columns, dtype=float).T, positions


def _check_producing(names, liquid):
    """Refuse shut-ins, late starts and abandonments, naming the longest usable window."""
    on = ~(liquid == 0).any(axis=1)
    measured = ~np.isnan(liquid)
    for j, name in enumerate(names):
        seen = np.flatnonzero(measured[:, j])
        if len(seen):
            on[:seen[0]] = False
            on[seen[-1] + 1:] = False
    if on.all() and measured.any(axis=0).all():
        return
    best, start = (0, 0), None
    for k, value in enumerate(np.r_[on, False]):
        if value and start is None:
            start = k
        elif not value and start is not None:
            if k - start > best[1] - best[0]:
                best = (start, k)
            start = None
    advice = (f"; the longest window with every producer on is periods {best[0]} to {best[1] - 1}"
              if best[1] else "; no period has every producer on")
    window = dict(limit=f"{best[0]}..{best[1] - 1}" if best[1] else "none")
    for j, name in enumerate(names):
        place = f"producers[{j}].liquid_rm3_per_day"
        off = np.flatnonzero(liquid[:, j] == 0)
        if len(off):
            k = int(off[0])
            raise _rejection("producer_shut_in", f"producer {name!r} is off in period {k}; a "
                             "shut-in or late start changes where the water goes, so it is not "
                             f"fitted{advice}", f"{place}[{k}]", value=0.0, unit="rm3/d", **window)
        seen = np.flatnonzero(measured[:, j])
        if not len(seen) or seen[0] > 0 or seen[-1] < len(liquid) - 1:
            raise _rejection("producer_history_incomplete", f"producer {name!r} has no rate at the "
                             "start or end of the history; give 0 if it was off"
                             f"{advice}", place, **window)


def _inflation(columns):
    """Variance inflation factor of each column against the others, and their correlations."""
    centred = columns - columns.mean(axis=0)
    norm = np.linalg.norm(centred, axis=0)
    unit = np.divide(centred, norm, out=np.zeros_like(centred), where=norm > 0)
    factors = np.ones(columns.shape[1])
    for i in range(columns.shape[1]):
        others = np.delete(unit, i, axis=1)
        if norm[i] > 0 and others.shape[1]:
            left = unit[:, i] - others @ np.linalg.lstsq(others, unit[:, i], rcond=None)[0]
            factors[i] = 1.0 / max(float(left @ left), 1e-12)
    return factors, unit.T @ unit


def _rmse(error) -> float:
    return float(np.sqrt(np.mean(np.square(error))))


def fit_connectivity(period_days: tuple[float, ...], injectors: tuple[Injector, ...],
                     producers: tuple[Producer, ...], *, holdout_periods: int) -> ConnectivityFit:
    """Fit the producer-based CRM and say which connectivities the data support.

    For each producer j, tau_j dq_j/dt + q_j = sum_i f_ij w_i (Holanda et al., 2018,
    Eq. 7 at constant bottomhole pressure), integrated over each period. f_ij >= 0 and the
    sum of f_ij over the producers is at most 1 for each injector. ``period_days`` are the
    lengths of consecutive periods, usually months. The last ``holdout_periods`` periods
    (0 for none) are left out of every estimate and used to compare the prediction with
    repeating the last measured rate and with sharing each injector by inverse distance.

    A connectivity is None, with its reasons, when the injector's rate hardly changed
    (``injector_not_varying``), its response moves with other injectors
    (``injectors_move_together``), the history has under 4 periods per parameter
    (``too_few_periods``) or under 3 time constants (``short_history``), or the 95 % limits
    are more than 0.3 apart (``wide_interval``). When the upper limit of the time constant is
    over 3 periods (``slow_response``) the value is still given, unless another reason applies,
    with limits 0 and 1. Distances under 1 m count as 1 m in the comparison by distance.

    What the result does not tell you:

    - Bottomhole pressures are assumed constant. A pump speed or pressure change in the
      history moves the connectivities, and the limits do not show it.
    - f_ij is pressure support, not the path of the injected water, and says nothing about
      oil, water cut or breakthrough.
    - The limits are statistical: they leave out the error of the model itself. One time
      constant per producer cannot follow a response that starts late or injectors that
      respond at very different speeds.
    - Water from an aquifer, or from a well not listed, is not modelled.
    """
    days = np.array([_number(d, "invalid_period", f"period_days[{k}]", "days", positive=True)
                     for k, d in enumerate(_sequence(period_days, "invalid_period",
                                                     "period_days", "a sequence of day counts"))])
    if not 2 <= len(days) <= _MAX_PERIODS:
        raise _rejection("history_limit", f"period_days needs 2 to {_MAX_PERIODS} periods, got "
                         f"{len(days)}", "period_days", value=len(days), limit=_MAX_PERIODS)
    injector_names, water, injector_xy = _wells(injectors, Injector, "injectors", len(days))
    producer_names, liquid, producer_xy = _wells(producers, Producer, "producers", len(days))
    pairs_given = len(injector_names) * len(producer_names)
    if pairs_given > _MAX_PAIRS:
        raise _rejection("invalid_well", f"injectors times producers must be at most {_MAX_PAIRS}, "
                         f"got {pairs_given}; fit a smaller area", "producers", value=pairs_given,
                         limit=_MAX_PAIRS)
    converted = sorted(set(injector_names) & set(producer_names))
    if converted:
        raise _rejection("converted_well", f"well {converted[0]!r} is both a producer and an "
                         "injector; a conversion changes where the water goes, so fit a window "
                         "before or after it", "producers", value=converted[0])
    if type(holdout_periods) is not int or not 0 <= holdout_periods <= len(days) - 2:
        raise _rejection("invalid_holdout", "holdout_periods must be an integer from 0 to "
                         f"{len(days) - 2}, got {_shown(holdout_periods)}", "holdout_periods",
                         value=_shown(holdout_periods), limit=len(days) - 2)
    _check_producing(producer_names, liquid)
    n = len(days) - holdout_periods
    for j, name in enumerate(producer_names):
        if np.isnan(liquid[:n, j]).all():
            raise _rejection("producer_history_incomplete", f"producer {name!r} has no rate in the "
                             "fitted periods", f"producers[{j}].liquid_rm3_per_day")

    grid = tau_grid(days[:n])
    grid_responses = responses(days[:n], water[:n], grid)
    fits = [_Fit(days[:n], water[:n], liquid[:n, j], grid, grid_responses)
            for j in range(len(producer_names))]
    joint_fit(fits)

    mean = water[:n].mean(axis=0)
    steady = water[:n].std(axis=0) <= _STEADY_VARIATION * mean
    duration = float(days[:n].sum())
    pairs, matches = [], []
    for j, (name, fit) in enumerate(zip(producer_names, fits)):
        lower, upper, tau_lower, tau_upper = limits(fit)
        few = len(fit.rates) < _PERIODS_PER_PARAMETER * (len(injector_names) + 1)
        short = duration < _TAUS_OF_HISTORY * fit.tau
        slow = tau_upper > _SLOW_RESPONSE_PERIODS * float(np.median(days[:n]))
        lagged = fit.design(fit.tau)[:, :-1]
        factors, correlations = _inflation(lagged)
        for i, injector in enumerate(injector_names):
            value = float(fit.theta[i])
            low, high = min(float(lower[i]), value), max(float(upper[i]), value)
            reasons = []
            if steady[i]:
                # A constant rate cannot be told from any other constant support.
                low, high = 0.0, 1.0
                reasons.append("injector_not_varying")
            if not steady[i] and factors[i] > _MAX_INFLATION:
                reasons.append("injectors_move_together")
            if few:
                reasons.append("too_few_periods")
            if short:
                reasons.append("short_history")
            if high - low > _MAX_WIDTH:
                reasons.append("wide_interval")
            withheld = bool(reasons)
            if slow:
                # One lag cannot follow a slow response, and the limits assume it can.
                low, high = 0.0, 1.0
                reasons.append("slow_response")
            pairs.append(PairConnectivity(
                injector=injector, producer=name, connectivity=None if withheld else value,
                lower=low, upper=high, reasons=tuple(reasons)))
        fitted = responses(days[:n], water[:n], [fit.tau])[0] @ fit.theta
        matches.append(ProducerFit(
            producer=name, time_constant_days=fit.tau, time_constant_lower_days=tau_lower,
            time_constant_upper_days=tau_upper, initial_rate_rm3_per_day=float(fit.theta[-1]),
            rmse_rm3_per_day=_rmse(fit.residuals()), fitted_rm3_per_day=tuple(fitted.tolist())))

    holdout = None
    if holdout_periods:
        positions = injector_xy + producer_xy
        weights = None
        if None not in positions:
            distance = np.linalg.norm(
                np.array(injector_xy)[:, None] - np.array(producer_xy)[None], axis=2)
            inverse = 1.0 / np.maximum(distance, 1.0)
            weights = inverse / inverse.sum(axis=1, keepdims=True)
        rows = []
        for j, (name, fit) in enumerate(zip(producer_names, fits)):
            seen = ~np.isnan(liquid[n:, j])
            if not seen.any():
                continue
            actual = liquid[n:, j][seen]
            predicted = (responses(days, water, [fit.tau])[0] @ fit.theta)[n:]
            last = fit.rates[-1]
            allocation = None
            if weights is not None:
                # One factor per producer, fitted on the training months only.
                shared = water @ weights[:, j]
                train = shared[:n][fit.seen]
                factor = float(train @ fit.rates / max(float(train @ train), 1e-300))
                allocation = _rmse(factor * shared[n:][seen] - actual)
            rows.append(HoldoutError(
                producer=name, periods=int(seen.sum()),
                model_rmse_rm3_per_day=_rmse(predicted[seen] - actual),
                last_rate_rmse_rm3_per_day=_rmse(last - actual),
                distance_rmse_rm3_per_day=allocation,
                distance_reason=None if weights is not None else "missing_coordinates",
                predicted_rm3_per_day=tuple(predicted.tolist())))
        holdout = tuple(rows)
    return ConnectivityFit(pairs=tuple(pairs), producers=tuple(matches), holdout=holdout,
                           fitted_periods=n, diagnostics=("bottomhole_pressure_not_checked",))


_warn_on_experimental_exports(__name__)
