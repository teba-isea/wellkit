"""Fetkovich type curves (SPE 4629, 1980) and the match of dated rates to them. Imports NumPy.

t_Dd = t_D / (A L) and q_Dd = q_D L, with A = (R^2-1)/2, L = ln R - 1/2 and R = r_e/r_w;
Q_Dd = Q_D / A. These are not the t_D and q_D of the radial functions. Contract:
specs/fetkovich-type-curves.md.
"""
from datetime import date
from functools import lru_cache
from itertools import product
from math import exp, log, pi

import numpy as np

from ..._validation import _iterable
from . import fetkovich_curves as _circle
from .fetkovich_records import (
    _T_DD, Estimate, FetkovichCurveError, FetkovichFit, FetkovichReservoir, FetkovichStem, _number,
)

# A stem with b > 0 is looked for above this t_Dd, where every closed circle still exceeds 1.
_JOIN_FROM = 0.02
_GRID = np.linspace(log(_T_DD[0]), log(_T_DD[1]), 3000)
_INFINITE_T_D = np.linspace(log(1e-3), log(1e13), 4000)
# ln(r_e/r_w) searched, and the closed circles tabulated between which the search interpolates.
_LOG_RATIOS = (log(10.0), log(1e5))
_TABLES = np.linspace(*_LOG_RATIOS, 161)
# The smallest b > 0 searched; b = 0, the closed circle itself, is searched apart.
_LEAST_B = 1e-3
_MAX_POINTS = 2000
_POOR_RMSE = 0.25
# A positive quantity is given as one value while its range spans at most this factor.
_FACTOR = 3.0
_B_WIDTH = 0.3
# The resolution of the search, added to each end of every range: b, ln(r_e/r_w), skin, and the
# logarithm of every other quantity. No range has zero width.
_PAD_B, _PAD_RATIO, _PAD_SKIN, _PAD = 0.01, 0.03, 0.01, 0.005
# Field units from SI: md, ft, cP, psi, bbl and day.
_MD, _FT, _PSI, _BBL = 9.869233e-16, 0.3048, 6894.757293168361, 0.158987294928
# t_D = _TIME k t / (phi mu c_t r_w^2) and q = _RATE k h dp q_D / (mu B).
_TIME = _MD * 86400.0 * _PSI / (1e-3 * _FT**2)
_RATE = 2.0 * pi * _MD * _FT * _PSI * 86400.0 / (1e-3 * _BBL)
_CUBIC_FT_PER_BBL = _BBL / _FT**3


def _arps(t_dd, b):
    """Unit Arps rate and cumulative (SPE 4629, Eqs. 1-5), continuous down to b = 0.

    ln q = -t phi with phi = ln(1 + b t)/(b t), and Q = (1 - q^(1-b))/(1-b).
    """
    t_dd = np.asarray(t_dd, dtype=float)
    z = b * t_dd
    small = z < 1e-8
    phi = np.where(small, 1.0 - z / 2.0, np.log1p(z) / np.where(small, 1.0, z))
    rate = np.exp(-t_dd * phi)
    if b == 1:
        return rate, np.log1p(t_dd)
    return rate, -np.expm1(-t_dd * phi * (1.0 - b)) / (1.0 - b)


def _closed(t_dd, ratio):
    area, size = _circle.scales(ratio)
    rate, total = _circle.rate_and_cumulative(np.atleast_1d(t_dd) * area * size, ratio)
    return rate * size, total / area


@lru_cache(maxsize=512)
def _join(ratio, b):
    """t_Dd where the closed-circle curve comes down to the Arps stem b, or None."""
    grid = np.exp(_GRID[_GRID >= log(_JOIN_FROM)])
    above = _closed(grid, ratio)[0] - _arps(grid, b)[0]
    crossed = np.nonzero(above <= 0)[0]
    if not crossed.size or crossed[0] == 0:
        return None
    low, high = grid[crossed[0] - 1], grid[crossed[0]]
    for _ in range(40):
        middle = (low + high) / 2.0
        if _closed(middle, ratio)[0][0] > _arps(middle, b)[0]:
            low = middle
        else:
            high = middle
    return float(high)


def _rows(values, field, origin):
    """Sorted (days since origin, value) of positive values at distinct dates after origin."""
    rows = []
    for index, row in enumerate(_iterable(values, field, code="invalid_observation")):
        if type(row) is not tuple or len(row) != 2 or type(row[0]) is not date:
            raise FetkovichCurveError("invalid_observation", f"{field}[{index}]", row,
                                      "a (datetime.date, number) pair", unit="")
        at, value = row
        if at <= origin:
            raise FetkovichCurveError("invalid_observation", f"{field}[{index}].at", at,
                                      f"a date after origin {origin}", unit="")
        rows.append(((at - origin).days,
                     _number(value, f"{field}[{index}]", 0.0, None, open_low=True, unit="")))
    rows.sort()
    for before, after in zip(rows, rows[1:]):
        if before[0] == after[0]:
            raise FetkovichCurveError("duplicate_date", field, after[0],
                                      "distinct dates (days after origin shown)", unit="days")
    return rows


def _stem_values(ratio, b, join, t_dd):
    """q_Dd and Q_Dd of one stem."""
    if join is None or t_dd <= join:
        rate, total = _closed(t_dd, ratio)
        return float(rate[0]), float(total[0])
    rate, total = _arps(t_dd, b)
    before = _closed(join, ratio)[1][0] - _arps(join, b)[1]
    return float(rate), float(before + total)


@lru_cache(maxsize=_TABLES.size)
def _table(index):
    """ln q_Dd and Q_Dd of one tabulated closed circle on _GRID.

    Computed at 500 times and splined in the logarithms: within 1e-6 of the curve itself.
    """
    from scipy.interpolate import CubicSpline

    nodes = np.linspace(_GRID[0], _GRID[-1], 500)
    rate, total = _closed(np.exp(nodes), float(np.exp(_TABLES[index])))
    rate = CubicSpline(nodes, np.log(np.maximum(rate, 1e-300)))(_GRID)
    return rate, np.exp(CubicSpline(nodes, np.log(total))(_GRID))


def _composite(log_ratio, b):
    """(ln q_Dd, ln Q_Dd) of u = ln t_Dd for any r_e/r_w and b, continuous in both for b > 0."""
    place = (log_ratio - _TABLES[0]) / (_TABLES[1] - _TABLES[0])
    index = min(int(place), _TABLES.size - 2)
    weight = place - index
    (rate, total), (next_rate, next_total) = _table(index), _table(index + 1)
    rate = rate + weight * (next_rate - rate)
    total = total + weight * (next_total - total)
    join = np.inf
    if b > 0:
        start = int(np.searchsorted(_GRID, log(_JOIN_FROM)))
        above = rate[start:] - np.log(np.maximum(_arps(np.exp(_GRID[start:]), b)[0], 1e-300))
        crossed = np.nonzero(above <= 0)[0]
        if crossed.size and crossed[0]:
            at = crossed[0]
            step = above[at - 1] / (above[at - 1] - above[at])
            join = _GRID[start + at - 1] + step * (_GRID[1] - _GRID[0])
            before = np.interp(join, _GRID, total) - _arps(np.exp(join), b)[1]

    def curve(u):
        low = np.interp(u, _GRID, rate)
        high = np.interp(u, _GRID, total)
        if np.isfinite(join):
            tail = u > join
            tail_rate, tail_total = _arps(np.exp(u[tail]), b)
            low[tail] = np.log(np.maximum(tail_rate, 1e-300))
            high[tail] = before + tail_total
        return low, np.log(high)

    return curve


def _decline(b):
    """(ln q, ln Q) of the unit Arps stem b."""
    def curve(u):
        rate, total = _arps(np.exp(u), b)
        return np.log(np.maximum(rate, 1e-300)), np.log(total)

    return curve


@lru_cache(maxsize=1)
def _infinite_table():
    rate, total = _circle.rate_and_cumulative(np.exp(_INFINITE_T_D), None)
    return np.log(rate), np.log(total)


def _infinite(u):
    rate, total = _infinite_table()
    return np.interp(u, _INFINITE_T_D, rate), np.interp(u, _INFINITE_T_D, total)


class _Data:
    def __init__(self, rates, totals):
        self.days = np.log([day for day, _ in rates])
        self.rates = np.log([value for _, value in rates])
        self.total_days = np.log([day for day, _ in totals])
        self.totals = np.log([value for _, value in totals])
        self.count = len(rates) + len(totals)
        every = np.concatenate((self.days, self.total_days))
        self.first, self.last = float(every.min()), float(every.max())

    def gaps(self, curve, x):
        """Observed minus curve at x = ln(dimensionless time per day), before ln q_i.

        ln q = ln q_i + ln q_Dd(x + ln t) and ln Q = ln q_i - x + ln Q_Dd(x + ln t), so the
        best ln q_i is the mean of the differences.
        """
        gap = self.rates - curve(x[:, None] + self.days)[0]
        if self.totals.size:
            gap = np.hstack((gap, self.totals + x[:, None]
                             - curve(x[:, None] + self.total_days)[1]))
        return gap

    def evaluate(self, curve, x):
        """SSE of the logarithms and ln q_i at each x."""
        gap = self.gaps(curve, x)
        level = gap.mean(axis=1)
        return ((gap - level[:, None]) ** 2).sum(axis=1), level


class _Family:
    """One family of curves: its nonlinear parameters besides x, each within bounds."""

    def __init__(self, data, curve, bounds=(), grid=_GRID):
        self.data, self.curve, self.bounds = data, curve, bounds
        self.low, self.high = grid[0] - data.first, grid[-1] - data.last
        self.seen = {}
        self.sse, self.best = self._search()

    def node(self, params):
        """(SSE, x) of the best x of one curve, and its coarse profile."""
        if params not in self.seen:
            curve = self.curve(*params)
            x = np.linspace(self.low, self.high, 120)
            coarse = self.data.evaluate(curve, x)[0]
            best, width = x[np.argmin(coarse)], x[1] - x[0]
            for _ in range(3):
                fine = np.linspace(max(self.low, best - width), min(self.high, best + width), 21)
                values = self.data.evaluate(curve, fine)[0]
                best, width = fine[np.argmin(values)], width / 10.0
            self.seen[params] = (float(values.min()), float(best), x, coarse)
        return self.seen[params]

    def _lattice(self, box, size):
        axes = [np.linspace(low, high, size) for low, high in box]
        return [tuple(float(v) for v in node) for node in product(*axes)], [
            axis[1] - axis[0] for axis in axes]

    def _search(self):
        """The least SSE and its (x, parameters): a lattice, then descent from its best nodes."""
        from scipy.optimize import least_squares

        nodes = self._lattice(self.bounds, 33 if len(self.bounds) == 1 else 17)[0]
        nodes.sort(key=lambda params: self.node(params)[0])
        best = (self.node(nodes[0])[0], (self.node(nodes[0])[1], *nodes[0]))

        def residuals(point):
            gap = self.data.gaps(self.curve(*point[1:]), point[:1])[0]
            return gap - gap.mean()

        low = [self.low, *(low for low, _ in self.bounds)]
        high = [self.high, *(high for _, high in self.bounds)]
        for params in nodes[:3]:
            start = np.clip((self.node(params)[1], *params), low, high)
            found = least_squares(residuals, start, bounds=(low, high), x_scale=0.1,
                                  diff_step=1e-7, ftol=1e-12, xtol=1e-12, max_nfev=200)
            sse = float((found.fun ** 2).sum())
            if sse < best[0]:
                best = (sse, tuple(float(v) for v in found.x))
        return best

    def _descend(self, point, held, limit):
        """Least SSE with parameter ``held`` fixed at point[held + 1], starting from point."""
        from scipy.optimize import least_squares

        free = [i for i in range(point.size) if i != held + 1]
        low = np.array([self.low, *(low for low, _ in self.bounds)])[free]
        high = np.array([self.high, *(high for _, high in self.bounds)])[free]

        def residuals(values):
            full = point.copy()
            full[free] = values
            gap = self.data.gaps(self.curve(*full[1:]), full[:1])[0]
            return gap - gap.mean()

        found = least_squares(residuals, np.clip(point[free], low, high), bounds=(low, high),
                              x_scale=0.1, diff_step=1e-7, ftol=1e-10, xtol=1e-10, max_nfev=60)
        full = point.copy()
        full[free] = found.x
        sse = float((found.fun ** 2).sum())
        # The descent is local: a whole profile over x guards against another basin of x.
        if sse > limit:
            other, x = self.node(tuple(float(v) for v in full[1:]))[:2]
            if other < sse:
                sse, full[0] = other, x
        return sse, full

    def _profile(self, held, limit):
        """Points along the profile of one parameter, out to where it leaves the limit."""
        low, high = self.bounds[held]
        step = (high - low) / 40.0
        inside = []
        for direction in (-1.0, 1.0):
            point = np.array(self.best)
            while True:
                value = min(high, max(low, point[held + 1] + direction * step))
                if value == point[held + 1]:
                    break
                trial = point.copy()
                trial[held + 1] = value
                sse, found = self._descend(trial, held, limit)
                if sse <= limit:
                    point = found
                    inside.append(point)
                    continue
                # Halve towards the edge of the accepted region.
                reach = value - point[held + 1]
                for _ in range(4):
                    reach /= 2.0
                    trial = point.copy()
                    trial[held + 1] += reach
                    sse, found = self._descend(trial, held, limit)
                    if sse <= limit:
                        point = found
                        inside.append(point)
                break
        return inside

    def accepted(self, limit):
        """Columns (x, ln q_i, parameters...) of the curves within limit, or None."""
        if self.sse > limit:
            return None
        # The optimum, the accepted nodes of the search (other basins) and each profile.
        points = {tuple(self.best[1:]): self.best[0]}
        for params, found in list(self.seen.items()):
            if found[0] <= limit:
                points.setdefault(params, found[1])
        for held in range(len(self.bounds)):
            for point in self._profile(held, limit):
                points.setdefault(tuple(float(v) for v in point[1:]), float(point[0]))
        columns = []
        for params, polished in points.items():
            x = self._accepted_x(params, limit, polished)
            sse, level = self.data.evaluate(self.curve(*params), x)
            keep = sse <= limit
            x, level = x[keep], level[keep]
            spread = np.sqrt((limit - sse[keep]) / self.data.count)
            columns.append(np.array([
                np.concatenate((x, x, x)),
                np.concatenate((level - spread, level, level + spread)),
                *(np.full(3 * x.size, value) for value in params)]))
        return np.hstack(columns)

    def _accepted_x(self, params, limit, best):
        _, _, coarse, values = self.node(params)
        inside = coarse[values <= limit]
        width = coarse[1] - coarse[0]
        low = min(best, inside.min()) if inside.size else best
        high = max(best, inside.max()) if inside.size else best
        return np.append(np.linspace(max(self.low, low - width), min(self.high, high + width), 101),
                         best)


def _estimate(name, best, values):
    low, high = float(min(values.min(), best)), float(max(values.max(), best))
    if name == "b":
        low, high = max(0.0, low - _PAD_B), min(1.0, high + _PAD_B)
        too_wide = high - low > _B_WIDTH + 2 * _PAD_B
    elif name == "skin":
        low, high = low - _PAD_SKIN, high + _PAD_SKIN
        too_wide = high - low > log(_FACTOR)
    else:
        pad = exp(_PAD_RATIO if name == "re_over_rw" else _PAD)
        low, high = low / pad, high * pad
        if name == "re_over_rw":
            low, high = max(low, exp(_LOG_RATIOS[0])), min(high, exp(_LOG_RATIOS[1]))
        too_wide = high > _FACTOR * low
    return Estimate(None if too_wide else float(best), low, high)


def _volumes(qi_per_di, radius, reservoir):
    """Drainage radius, area and oil in place from q_i/D_i (bbl) or a radius in ft."""
    drop = reservoir.initial_pressure_psia - reservoir.bottomhole_pressure_psia
    if radius is None:
        pore = qi_per_di * reservoir.formation_volume_factor_rb_stb / (
            reservoir.total_compressibility_per_psi * drop)
        radius = np.sqrt(pore * _CUBIC_FT_PER_BBL / (pi * reservoir.thickness_ft * reservoir.porosity))
    else:
        pore = (pi * radius**2 * reservoir.thickness_ft * reservoir.porosity / _CUBIC_FT_PER_BBL)
    oil = pore * (1.0 - reservoir.water_saturation) / reservoir.formation_volume_factor_rb_stb
    return {"drainage_radius_ft": radius, "drainage_area_acres": pi * radius**2 / 43560.0,
            "oil_in_place_stb": oil}


def _circle_values(ratio, x, level, reservoir):
    """Every reported quantity for closed-circle matches: x = ln D_i, level = ln q_i."""
    qi, di = np.exp(level), np.exp(x)
    out = {"re_over_rw": ratio, "rate_match_bbl_day": qi, "time_match_days": 1.0 / di}
    if reservoir is None:
        return out
    area, size = (ratio**2 - 1.0) / 2.0, np.log(ratio) - 0.5
    drop = reservoir.initial_pressure_psia - reservoir.bottomhole_pressure_psia
    permeability = qi * reservoir.viscosity_cp * reservoir.formation_volume_factor_rb_stb * size / (
        _RATE * reservoir.thickness_ft * drop)
    well = np.sqrt(_TIME * permeability / (
        reservoir.porosity * reservoir.viscosity_cp * reservoir.total_compressibility_per_psi
        * di * area * size))
    out |= {"permeability_md": permeability, "effective_wellbore_radius_ft": well,
            "skin": np.log(reservoir.wellbore_radius_ft / well)}
    return out | _volumes(qi / di, ratio * well, reservoir)


def _infinite_values(x, level, reservoir):
    """x = -ln(tau/day) and level = ln of the rate per unit q_D."""
    if reservoir is None:
        return {}
    drop = reservoir.initial_pressure_psia - reservoir.bottomhole_pressure_psia
    permeability = np.exp(level) * reservoir.viscosity_cp * reservoir.formation_volume_factor_rb_stb / (
        _RATE * reservoir.thickness_ft * drop)
    well = np.sqrt(_TIME * permeability * np.exp(-x) / (
        reservoir.porosity * reservoir.viscosity_cp * reservoir.total_compressibility_per_psi))
    return {"permeability_md": permeability, "effective_wellbore_radius_ft": well,
            "skin": np.log(reservoir.wellbore_radius_ft / well)}


def _arps_values(x, level, reservoir):
    qi, di = np.exp(level), np.exp(x)
    out = {"rate_match_bbl_day": qi, "time_match_days": 1.0 / di}
    return out if reservoir is None else out | _volumes(qi / di, None, reservoir)


_NAMES = ("re_over_rw", "b", "rate_match_bbl_day", "time_match_days", "permeability_md", "skin",
          "effective_wellbore_radius_ft", "drainage_radius_ft", "drainage_area_acres",
          "oil_in_place_stb")
_VOLUMES = _NAMES[7:]


def fit_fetkovich(points, *, origin, cumulative=None, reservoir=None, rate_noise_fraction=0.02):
    """Match (date, bbl/day) rates and optional (date, bbl) cumulative to the plate."""
    if type(origin) is not date:
        raise FetkovichCurveError("date_required", "origin", origin, "a datetime.date", unit="")
    if reservoir is not None and type(reservoir) is not FetkovichReservoir:
        raise FetkovichCurveError("invalid_reservoir", "reservoir", reservoir,
                                  "a FetkovichReservoir or None", unit="")
    noise = _number(rate_noise_fraction, "rate_noise_fraction", 0.001, 0.5)
    rates = _rows(points, "points", origin)
    totals = [] if cumulative is None else _rows(cumulative, "cumulative", origin)
    if any(after[1] < before[1] for before, after in zip(totals, totals[1:])):
        raise FetkovichCurveError("invalid_observation", "cumulative", totals,
                                  "cumulative volumes that do not decrease", unit="")
    if not 6 <= len(rates) <= _MAX_POINTS or len(totals) > _MAX_POINTS:
        raise FetkovichCurveError("insufficient_points", "points", len(rates),
                                  f"from 6 to {_MAX_POINTS} dated values", unit="")
    data = _Data(rates, totals)
    if data.last - data.first > log(1e5):
        raise FetkovichCurveError("invalid_domain", "points", rates[-1][0] / rates[0][0],
                                  "a last elapsed time at most 1e5 times the first")

    return _match(data, reservoir, noise)


def _match(data, reservoir, noise):
    from scipy.stats import f

    closed = _Family(data, lambda r: _composite(r, 0.0), (_LOG_RATIOS,))
    joined = _Family(data, _composite, (_LOG_RATIOS, (_LEAST_B, 1.0)))
    infinite = _Family(data, lambda: _infinite, grid=_INFINITE_T_D)
    exponential = _Family(data, lambda: _decline(0.0))
    arps = _Family(data, _decline, ((0.0, 1.0),))
    least = [min(closed.sse, joined.sse), infinite.sse, min(exponential.sse, arps.sse)]
    sse = min(least)
    freedom = data.count - 4
    variance = max(sse / freedom, log(1.0 + noise * noise))
    # The coverage is decided at 95 %. The ranges are wider, at 99 %: in simulation the 95 % ones
    # held the truth less often than 95 % of the time (specs/fetkovich-type-curves.md).
    limit = sse + float(f.ppf(0.95, 1, freedom)) * variance
    wide = sse + float(f.ppf(0.99, 1, freedom)) * variance
    composite_fits, infinite_fits, arps_fits = (value <= limit for value in least)
    if infinite_fits and arps_fits:
        coverage = "undetermined"
    elif infinite_fits:
        coverage = "transient_only"
    elif arps_fits:
        coverage = "depletion_only"
    else:
        coverage = "transient_and_depletion"

    rmse = (sse / data.count) ** 0.5
    estimates = dict.fromkeys(_NAMES)
    stem, status, diagnostics = None, "converged", []
    if rmse > _POOR_RMSE:
        status, coverage = "poor_match", "undetermined"
    elif coverage == "transient_only":
        cloud = infinite.accepted(wide)
        best = _infinite_values(np.array(infinite.best[:1]), data.evaluate(
            _infinite, np.array(infinite.best[:1]))[1], reservoir)
        sets = [_infinite_values(cloud[0], cloud[1], reservoir)]
        # Closed circles that also fit have the same k and r_w', seen with a little boundary.
        if reservoir is not None:
            for owner in (closed, joined):
                also = owner.accepted(wide)
                if also is not None:
                    sets.append(_circle_values(np.exp(also[2]), also[0], also[1], reservoir))
        for name in best:
            estimates[name] = _estimate(name, best[name][0],
                                        np.concatenate([each[name] for each in sets]))
    elif coverage != "undetermined":
        # (family, whether b is free in it, whether it is a plain Arps curve)
        owners = [(closed, False, False), (joined, True, False)]
        if coverage == "depletion_only":
            # Depletion alone may be read as a closed circle or as Arps: every reading that fits.
            owners += [(exponential, False, True), (arps, True, True)]

        def values(owner, x, level, params):
            """Every quantity of curves of one family, with b."""
            _, free, plain = owner
            b = params[-1] if free else np.zeros(x.shape)
            if plain:
                out = _arps_values(x, level, reservoir)
            else:
                out = _circle_values(np.exp(params[0]), x, level, reservoir)
            return out | {"b": b}

        def optimum(owner):
            family = owner[0]
            x = np.array(family.best[:1])
            level = data.evaluate(family.curve(*family.best[1:]), x)[1]
            return values(owner, x, level, [np.array([v]) for v in family.best[1:]])

        clouds = []
        for owner in owners:
            cloud = owner[0].accepted(wide)
            if cloud is not None:
                clouds.append((owner, values(owner, cloud[0], cloud[1], cloud[2:])))
        if not any(not owner[2] for owner, _ in clouds):
            # Rates that follow Arps from the start, before any closed circle could, match none.
            diagnostics.append("no_closed_circle_curve_matches")
        leader = min((owner for owner, _ in clouds), key=lambda owner: owner[0].sse)
        best = optimum(leader)

        def joined_values(name, among):
            return np.concatenate([each[name] for _, each in among if name in each])

        for name in best:
            estimates[name] = _estimate(name, best[name][0], joined_values(name, clouds))

        # Volumes rest on single-phase flow, which is b = 0; a stem with b > 0 is empirical.
        single = [(owner, each) for owner, each in clouds if not owner[1]]
        if reservoir is not None and single and estimates["b"].value is not None:
            top = optimum(min((owner for owner, _ in single), key=lambda owner: owner[0].sse))
            for name in _VOLUMES:
                estimates[name] = _estimate(name, top[name][0], joined_values(name, single))
            diagnostics.append("volume_assumes_single_phase")
        else:
            for name in _VOLUMES:
                estimates[name] = None
            if reservoir is not None:
                diagnostics.append("no_volume_unless_b_is_zero")
        if estimates["b"].high > _PAD_B:
            diagnostics.append("b_above_zero_is_empirical")
        if coverage == "depletion_only":
            for name in ("re_over_rw", "permeability_md", "skin", "effective_wellbore_radius_ft"):
                estimates[name] = None
        else:
            ratio = estimates["re_over_rw"]
            if (ratio.low <= exp(_LOG_RATIOS[0] + _PAD_RATIO)
                    or ratio.high >= exp(_LOG_RATIOS[1] - _PAD_RATIO)):
                diagnostics.append("re_over_rw_at_search_limit")
            family = leader[0]
            if leader[1] and family.curve(*family.best[1:])(
                    np.array([family.best[0] + data.last]))[1][0] > 0:
                diagnostics.append("beyond_closed_volume")
            if ratio.value is not None and estimates["b"].value is not None:
                stem = FetkovichStem(float(best["re_over_rw"][0]), float(best["b"][0]))
    if reservoir is None:
        diagnostics.append("no_reservoir_properties")
    wanted = _NAMES if reservoir is not None else _NAMES[:4]
    undetermined = tuple(name for name in wanted
                         if estimates[name] is None or estimates[name].value is None)
    return FetkovichFit(status, coverage, *(estimates[name] for name in _NAMES), stem, rmse,
                        undetermined, tuple(diagnostics))
