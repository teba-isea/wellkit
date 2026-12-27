"""How often the 95 % intervals of ``fit_curve`` hold the true value, through the installed API.

Run with python -I against an installed wheel. Synthetic curves of known shape get Gaussian
noise of 0.01 in relative permeability, clipped at zero, and are fitted again. Rows that the
fit refuses are counted and left out of the coverage. Noise of one size at every saturation
and an exact form are the best case for these intervals: real measurements meet neither.
"""
import random
from collections import Counter

from wellkit import WellkitError, relative_permeability as rp, waterflood

ENDS = dict(connate_water_saturation=0.2, residual_oil_saturation=0.2, water_end_point=0.4,
            oil_end_point=0.9)
TRUE = {"corey": {"water": (3.0,), "oil": (2.0,)},
        "let": {"water": (2.0, 3.0, 1.5), "oil": (3.0, 2.0, 1.2)}}
NOISE = 0.01
DRAWS = 400


def true_rows(model, saturations):
    if model == "corey":
        return rp.corey(water_saturations=saturations, water_exponent=TRUE[model]["water"][0],
                        oil_exponent=TRUE[model]["oil"][0], **ENDS)
    water, oil = (rp.LetShape(**dict(zip("let", TRUE[model][p]))) for p in ("water", "oil"))
    return rp.let(water_saturations=saturations, water=water, oil=oil, **ENDS)


def coverage(model, count, seed=1):
    """Share of intervals that hold the truth: each parameter, the curve, and refusals."""
    rng = random.Random(seed)
    saturations = tuple(0.2 + 0.6 * (i + 1) / (count + 1) for i in range(count))
    exact = true_rows(model, saturations)
    band = true_rows(model, tuple(0.2 + 0.6 * i / 20 for i in range(20)) + (0.8,))
    parameters, curve, refused, fitted = Counter(), Counter(), Counter(), 0
    for _ in range(DRAWS):
        rows = tuple(waterflood.RelativePermeabilityPoint(
            r.water_saturation, max(r.water + rng.gauss(0, NOISE), 0.0),
            max(r.oil + rng.gauss(0, NOISE), 0.0)) for r in exact)
        try:
            fit = rp.fit_curve(rows, model=model, **ENDS)
        except WellkitError as error:
            refused[error.code] += 1
            continue
        fitted += 1
        for phase in ("water", "oil"):
            for i, (found, value) in enumerate(zip(getattr(fit, phase).parameters,
                                                   TRUE[model][phase])):
                parameters[f"{phase} {i}"] += found.low <= value <= found.high
        for true, row in list(zip(band, fit.curve))[1:-1]:
            curve["water"] += row.water_low - 1e-12 <= true.water <= row.water_high + 1e-12
            curve["oil"] += row.oil_low - 1e-12 <= true.oil <= row.oil_high + 1e-12
    if not fitted:
        return {}, {}, dict(refused), fitted
    return ({k: round(v / fitted, 3) for k, v in parameters.items()},
            {k: round(v / (fitted * 19), 3) for k, v in curve.items()}, dict(refused), fitted)


def main():
    print(f"noise {NOISE}, {DRAWS} draws; parameter coverage, curve coverage, refusals, fits")
    for model, counts in (("corey", (3, 6, 12)), ("let", (5, 8, 15))):
        for count in counts:
            print(model, count, "rows:", *coverage(model, count))


if __name__ == "__main__":
    main()
