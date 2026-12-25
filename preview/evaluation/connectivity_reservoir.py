"""Single-phase finite-difference reservoir that makes connectivity cases of known answer.

Independent of the capacitance-resistance equations: cells exchange fluid by Darcy's law and
store it by compressibility, and time advances by implicit Euler in one-day steps. Producers
are held at a bottomhole pressure through Peaceman's well index; injectors are rate sources.
The true connectivity of a pair is the share of one injector's water that leaves through one
producer at steady state.

The well positions, streaks and permeabilities are those of the 5x4 synthetic field of DOE
report OSTI 891069 (Figure 1). Porosity, viscosity and injection rates are chosen here: the
report does not print them. Storage is tuned, as noted at STORAGE_PER_PA.
"""
import numpy as np
from scipy.sparse import csc_matrix, diags
from scipy.sparse.linalg import splu

CELLS = 31
# The report's text gives 40 ft cells and also 800 ft between the nearest wells; its figure puts
# them 10 cells apart, so 40 ft cells would make 400 ft. The 800 ft is kept here.
DX_M = 24.384                       # 80 ft
THICKNESS_M = 9.144
POROSITY = 0.18
VISCOSITY_PA_S = 0.5e-3
MILLIDARCY_M2 = 9.869233e-16
WELL_RADIUS_M = 0.1
# A tuning number for storage, not a fluid property. The report prints compressibilities (oil
# 5e-6, water 1e-6 and rock 1e-6 1/psi, or 7.3e-10, 1.5e-10 and 1.5e-10 1/Pa) but not porosity,
# viscosity or saturations. With the porosity and viscosity above, this value makes the time
# constants fitted on the streak case match Table 2 of the report (0.24, 1.48, 2.42 and 1.04
# months), so it also stands for what is not printed. The printed connectivities played no part
# in the choice.
STORAGE_PER_PA = 4.5e-9

#: column, row (1-based, as in the figure)
INJECTORS = {"I01": (6, 6), "I02": (26, 6), "I03": (16, 16), "I04": (6, 26), "I05": (26, 26)}
PRODUCERS = {"P01": (16, 6), "P02": (6, 16), "P03": (26, 16), "P04": (16, 26)}


def position_m(cell):
    return ((cell[0] - 0.5) * DX_M, (cell[1] - 0.5) * DX_M)


def permeability_md(kind):
    """"homogeneous" (40 md), "streaks" (5 md, 1000 md I01-P01 and 500 md I03-P04) or
    "sealed" (40 md with a barrier that leaves I02, I05 and P03 alone on one side)."""
    if kind == "sealed":
        field = np.full((CELLS, CELLS), 40.0)
        field[:, 20] = 1e-12
        return field
    if kind == "homogeneous":
        return np.full((CELLS, CELLS), 40.0)
    if kind != "streaks":
        raise ValueError(kind)
    field = np.full((CELLS, CELLS), 5.0)    # indexed [row, column]
    field[5, 5:16] = 1000.0
    field[15:26, 15] = 500.0
    return field


class Reservoir:
    def __init__(self, permeability, compressibility_per_pa=STORAGE_PER_PA):
        k = permeability * MILLIDARCY_M2
        index = np.arange(CELLS * CELLS).reshape(CELLS, CELLS)
        rows, cols, values = [], [], []
        for a, b, ka, kb in ((index[:, :-1], index[:, 1:], k[:, :-1], k[:, 1:]),
                             (index[:-1, :], index[1:, :], k[:-1, :], k[1:, :])):
            # square cells: face area over spacing is the thickness
            t = (2 * ka * kb / (ka + kb) * THICKNESS_M / VISCOSITY_PA_S).ravel()
            a, b = a.ravel(), b.ravel()
            rows += [a, b, a, b]
            cols += [a, b, b, a]
            values += [t, t, -t, -t]
        n = CELLS * CELLS
        flow = csc_matrix((np.concatenate(values), (np.concatenate(rows), np.concatenate(cols))),
                          shape=(n, n))
        self.producer_cells = [index[r - 1, c - 1] for c, r in PRODUCERS.values()]
        self.injector_cells = [index[r - 1, c - 1] for c, r in INJECTORS.values()]
        well = 2 * np.pi * k.ravel()[self.producer_cells] * THICKNESS_M / (
            VISCOSITY_PA_S * np.log(0.2 * DX_M / WELL_RADIUS_M))
        well_diagonal = np.zeros(n)
        well_diagonal[self.producer_cells] = well
        self.flow = flow
        self.well_index = well
        self.matrix = (flow + diags(well_diagonal)).tocsc()
        self.storage = POROSITY * compressibility_per_pa * DX_M * DX_M * THICKNESS_M

    def connectivity(self):
        """True shares [injector, producer] from one steady unit injection each."""
        solve = splu(self.matrix).solve
        shares = []
        for cell in self.injector_cells:
            source = np.zeros(CELLS * CELLS)
            source[cell] = 1.0
            shares.append(self.well_index * solve(source)[self.producer_cells])
        return np.array(shares)

    def simulate(self, injection_m3_per_day, days_per_period=30, bhp_pa=None, on=None):
        """Average producer rates [period, producer] for constant injection in each period.

        The field starts at the steady state of the first period's rates. bhp_pa
        [period, producer] is relative to the common reference pressure; None holds it at 0.
        on [period, producer] shuts a producer where False.
        """
        day = 86400.0
        n = CELLS * CELLS
        injection = np.asarray(injection_m3_per_day, dtype=float) / day
        periods = len(injection)
        bhp = np.zeros((periods, len(PRODUCERS))) if bhp_pa is None else np.asarray(bhp_pa)
        on = np.ones((periods, len(PRODUCERS)), bool) if on is None else np.asarray(on, bool)
        factored = {}

        def index_of(k):
            return np.where(on[k], self.well_index, 0.0)

        def step(k):
            key = tuple(on[k])
            if key not in factored:
                diagonal = np.full(n, self.storage / day)
                diagonal[self.producer_cells] += index_of(k)
                factored[key] = splu((self.flow + diags(diagonal)).tocsc())
            return factored[key].solve

        def source(k):
            s = np.zeros(n)
            s[self.injector_cells] += injection[k]
            s[self.producer_cells] += index_of(k) * bhp[k]
            return s

        first = np.zeros(n)
        first[self.producer_cells] = index_of(0)
        pressure = splu((self.flow + diags(first)).tocsc()).solve(source(0))
        rates = np.empty((periods, len(PRODUCERS)))
        for k in range(periods):
            s, solve, well = source(k), step(k), index_of(k)
            total = np.zeros(len(PRODUCERS))
            for _ in range(days_per_period):
                pressure = solve(s + self.storage / day * pressure)
                total += well * (pressure[self.producer_cells] - bhp[k])
            rates[k] = total / days_per_period * day
        return rates


def injection_rates(periods, seed, mean=200.0, spread=0.5, persistence=0.6, injectors=len(INJECTORS)):
    """Autocorrelated, independent, non-negative monthly injection rates in m3/d."""
    rng = np.random.default_rng(seed)
    level = np.empty((periods, injectors))
    state = rng.standard_normal(injectors)
    for k in range(periods):
        state = persistence * state + np.sqrt(1 - persistence ** 2) * rng.standard_normal(injectors)
        level[k] = state
    return np.clip(mean * (1 + spread * level), 0.0, None)
