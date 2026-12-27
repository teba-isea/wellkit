"""Bubblepoint and volume factor of oil on open measured samples, split by laboratory report.

The samples are third-party tables that Wellkit does not ship. Download them into one
directory, as specs/pvt-oil-density.md describes, and pass it::

    uv run --with openpyxl==3.1.5 --with pyrestoolbox==3.10.3 \
        python evaluation/evaluate_oil_density.py DATA_DIR choose
    ... DATA_DIR confirm

``choose`` prints the half used to pick a method and ``confirm`` the other half. The half
of an oil follows from its API, temperature and solution gas-oil ratio, so the same oil
reprinted in two tables falls in one half. pyResToolbox is GPL-3.0 and is only called here;
without it its column is left out.
"""
import csv
import hashlib
from math import exp, log
import pathlib
import re
import statistics
import subprocess
import sys
import warnings

from wellkit._kernels.pvt import oil_density as new
from wellkit._kernels.pvt.oil_checked_state import _volume_factor
from wellkit._kernels.pvt.oil_transport import (_dead_viscosity, _live_viscosity,
                                                _live_viscosity_kartoatmodjo)

try:
    from pyrestoolbox import oil as res
except ImportError:
    res = None

warnings.simplefilter("ignore")
WATER, GAS_MASS = 62.368, .01357
# One row per variable (ln Rsb, API, gas gravity, degF), lowest power first.
VALKO_MCCAIN = (
    (-5.48, -.0378, .281, -.0206),
    (1.27, -.0449, 4.36e-4, -4.76e-6),
    (4.51, -10.84, 8.39, -2.34),
    (-.7835, 6.23e-3, -1.22e-5, 1.03e-8),
)


def _number(text):
    try:
        return float(text)
    except (TypeError, ValueError):
        return None


def jupri(folder):
    """Table 6 of the UTP dissertation, the De Ghetto oils. Text by poppler's pdftotext."""
    text = subprocess.run(["pdftotext", "-layout", str(folder / "A/jupri.pdf"), "-"],
                          capture_output=True, text=True, check=True).stdout
    for line in text.splitlines():
        parts = line.split()
        if len(parts) == 11 and all(re.fullmatch(r"\d+(\.\d+)?", part) for part in parts):
            _, api, t, _, rs, pb, gas, bo, dead, live, _ = map(float, parts)
            yield dict(set="A", api=api, t=t, rs=rs, pb=pb, gas=gas, bo=bo, dead=dead, live=live)


def rashidi(folder):
    import openpyxl
    sheet = openpyxl.load_workbook(folder / "R/mmc1.xlsx", read_only=True,
                                   data_only=True)["Dataset567"]
    for row in list(sheet.iter_rows(values_only=True))[1:]:
        if _number(row[0]) is not None:
            t, rs, gas, api, _, bo, pb = map(_number, row[1:8])
            yield dict(set="R", api=api, t=t, rs=rs, pb=pb, gas=gas, bo=bo)


def compilation(folder):
    with open(folder / "N/pvt_clean.csv", newline="") as handle:
        for row in csv.DictReader(handle):
            yield dict(set="N", **{key: _number(row[column]) for key, column in (
                ("api", "api"), ("t", "temp"), ("rs", "rs"), ("pb", "pb"), ("gas", "gg"),
                ("bo", "bo"), ("dead", "mu_dead"), ("live", "mu_sat"))})


def samples(folder):
    """Complete rows inside the input window of ``fluids.oil``, one per oil."""
    seen = set()
    for row in (*jupri(folder), *rashidi(folder), *compilation(folder)):
        if not all(row[key] for key in ("api", "t", "rs", "pb", "gas", "bo")):
            continue
        # Two volume factors of the dissertation print without their decimal point.
        if not (1 <= row["bo"] < 5 and 130 <= row["pb"] <= 7000 and 16.5 <= row["api"] <= 57 and 100 <= row["t"] <= 325
                and .59 <= row["gas"] <= 1.7 and 20 <= row["rs"] <= 2200):
            continue
        key, row["half"] = key_and_half(row)
        if key not in seen:
            seen.add(key)
            yield row


def key_and_half(row):
    key = f"{row['api']:.1f}|{row['t']:.0f}|{row['rs']:.0f}"
    return key, ("choose", "confirm")[hashlib.sha256(key.encode()).digest()[0] % 2]


def viscosity_samples(folder):
    """Rows with a dead and a saturated viscosity, one per oil, from sets A and N."""
    seen = set()
    for row in (*jupri(folder), *compilation(folder)):
        if not all(row[name] for name in ("api", "t", "rs", "dead", "live")):
            continue
        if not (row["dead"] > 0 and row["live"] > 0 and 20 <= row["rs"] <= 2200):
            continue
        key, row["half"] = key_and_half(row)
        if key not in seen:
            seen.add(key)
            yield row


def chew_connally(dead, rs):
    return (.2 + .8*10**(-.00081*rs)) * dead**(.43 + .57*10**(-.00072*rs))


LIVE = {
    "Beggs-Robinson": _live_viscosity,
    "Chew-Connally": chew_connally,
    "Kartoatmodjo-Schmidt": _live_viscosity_kartoatmodjo,
    "KS to 22.3 API, else BR": None,
}


def viscosities(row, dead):
    values = {name: method(dead, row["rs"]) for name, method in LIVE.items() if method}
    values["KS to 22.3 API, else BR"] = values[
        "Kartoatmodjo-Schmidt" if row["api"] <= 22.3 else "Beggs-Robinson"]
    return values


def viscosity_table(rows, correlated):
    groups = (
        ("all", lambda row: True),
        ("set A", lambda row: row["set"] == "A"),
        ("set N", lambda row: row["set"] == "N"),
        ("API under 16.5", lambda row: row["api"] < 16.5),
        ("API 16.5 to 22.3", lambda row: 16.5 <= row["api"] <= 22.3),
        ("API above 22.3", lambda row: row["api"] > 22.3),
    )
    if correlated:
        # The dead oil ``fluids.oil`` computes, inside the data of Ng and Egbogah.
        rows = [row for row in rows if 100 <= row["t"] <= 176 and 16.5 <= row["api"] <= 57]
    for row in rows:
        dead = _dead_viscosity(row["t"], row["api"]) if correlated else row["dead"]
        row["mus"] = viscosities(row, dead)
    for title, wanted in groups:
        chosen = [row for row in rows if wanted(row)]
        if chosen:
            print(f"  {title}, {len(chosen)} oils: median / mean absolute, mean, percent")
            for name in LIVE:
                errors = [100*(row["mus"][name]/row["live"] - 1) for row in chosen]
                size = [abs(error) for error in errors]
                print(f"    {name:28s} {statistics.median(size):5.1f} / "
                      f"{statistics.mean(size):5.1f}  {statistics.mean(errors):+6.1f}")


def fluid(row):
    return dict(temperature_f=row["t"], stock_tank_api=row["api"], gas_specific_gravity=row["gas"],
                solution_gor_at_bubblepoint_scf_stb=row["rs"])


def standing_pb(row):
    # The kernel refuses a result outside 130-7000 psia; the error still counts here.
    t, api, gas, rs = row["t"], row["api"], row["gas"], row["rs"]
    return 18.2 * ((rs/gas)**.83 * 10**(.00091*t - .0125*api) - 1.4)


def valko_pb(row):
    """Valko and McCain (2003) as printed by El-Banbi (2018), PDF page 257."""
    variables = (log(row["rs"]), row["api"], row["gas"], row["t"])
    z = sum(c0 + c1*v + c2*v*v + c3*v**3 for (c0, c1, c2, c3), v in zip(VALKO_MCCAIN, variables))
    return exp(7.475 + .713*z + .0075*z*z)


def velarde_pb(row):
    x = .013098*row["t"]**.282372 - 8.2e-6*row["api"]**2.176124
    core = row["rs"]**.081465 * row["gas"]**-.161488 * 10**x - .740152
    return 1091.47 * max(core, 0)**5.354891


PB = {"Standing": standing_pb, "Valko-McCain": valko_pb, "Velarde": velarde_pb}


def mccain_hill_bo(row, pressure):
    density = new.mccain_hill_density(row["rs"], pressure, row["t"], row["api"], row["gas"])
    oil_gravity = 141.5 / (131.5 + row["api"])
    return (WATER*oil_gravity + GAS_MASS*row["rs"]*row["gas"]) / density


BO = {
    "Standing": lambda row, pb: _volume_factor("standing_1947", row["rs"], fluid(row))[0],
    "Al-Marhoun": lambda row, pb: _volume_factor("al_marhoun_1992", row["rs"], fluid(row))[0],
    "McCain-Hill": mccain_hill_bo,
}


def default_bo(row):
    """The choice ``fluids.oil`` makes today."""
    narrow = row["api"] < 45 and row["gas"] <= .95 and row["rs"] <= 1425
    return BO["Standing" if narrow else "Al-Marhoun"](row, None)


def predictions(row):
    """Every method on one oil: {name: value}, for Pb and for Bo."""
    pb = {name: method(row) for name, method in PB.items()}
    bo = {"default of 0.9.0": default_bo(row),
          **{name: BO[name](row, None) for name in ("Standing", "Al-Marhoun")}}
    # Bo at the bubblepoint each method computes, then at the measured one.
    for name, value in pb.items():
        bo[f"McCain-Hill, Pb {name}"] = mccain_hill_bo(row, value)
    bo["McCain-Hill, measured Pb"] = mccain_hill_bo(row, row["pb"])
    bo["MH to 22.3 API, else Al-Marhoun"] = (
        bo["McCain-Hill, Pb Standing"] if row["api"] <= 22.3 else bo["Al-Marhoun"])
    if res is not None:
        oil_gravity = 141.5 / (131.5 + row["api"])
        value = float(res.oil_pbub(row["api"], row["t"], row["rs"], sg_g=row["gas"]))
        pb["pyResToolbox"] = value
        bo["pyResToolbox"] = float(res.oil_bo(value, value, row["t"], row["rs"], row["rs"],
                                              oil_gravity, sg_g=row["gas"]))
    return pb, bo


GROUPS = (
    ("all", lambda row: True),
    ("set A", lambda row: row["set"] == "A"),
    ("set R", lambda row: row["set"] == "R"),
    ("set N", lambda row: row["set"] == "N"),
    ("API up to 22.3", lambda row: row["api"] <= 22.3),
    ("API above 45", lambda row: row["api"] > 45),
    ("gas above 0.95", lambda row: row["gas"] > .95),
    ("Rs above 1425", lambda row: row["rs"] > 1425),
)


def table(rows, column, truth):
    names = list(rows[0][column])
    for title, wanted in GROUPS:
        chosen = [row for row in rows if wanted(row)]
        if not chosen:
            continue
        print(f"  {title}, {len(chosen)} oils: median / mean absolute, mean, percent")
        for name in names:
            errors = [100*(row[column][name]/row[truth] - 1) for row in chosen]
            size = [abs(error) for error in errors]
            print(f"    {name:28s} {statistics.median(size):5.1f} / {statistics.mean(size):5.1f}"
                  f"  {statistics.mean(errors):+6.1f}")


def main(folder, half):
    rows = [row for row in samples(pathlib.Path(folder)) if row["half"] == half]
    for row in rows:
        row["pbs"], row["bos"] = predictions(row)
    print(f"Half {half!r}: {len(rows)} oils")
    print("Bubblepoint pressure at the measured Rs")
    table(rows, "pbs", "pb")
    print("Volume factor at the bubblepoint")
    table(rows, "bos", "bo")
    live = [row for row in viscosity_samples(pathlib.Path(folder)) if row["half"] == half]
    print("Viscosity at the bubblepoint from the measured dead oil")
    viscosity_table(live, correlated=False)
    print("Viscosity at the bubblepoint from the Ng-Egbogah dead oil")
    viscosity_table(live, correlated=True)


if __name__ == "__main__":
    if len(sys.argv) != 3 or sys.argv[2] not in ("choose", "confirm"):
        sys.exit(__doc__)
    main(*sys.argv[1:])
