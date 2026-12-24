"""Printed and hand-worked cases of the pcp and diluent functions made stable after the first ones.

Every expectation is a value a source prints or arithmetic written out in the case file, and
every result comes from ``wellkit.call`` of the installed package and goes through JSON both ways.
"""

import json
import warnings
from math import isclose, sqrt
from pathlib import Path

from wellkit import ExperimentalWarning

warnings.filterwarnings("error", category=ExperimentalWarning)

from wellkit import call, dumps, from_dict, loads, to_dict  # noqa: E402

CASES = Path(__file__).resolve().parents[1] / "specs" / "cases"


def case(name):
    return json.loads((CASES / f"{name}.json").read_text(encoding="utf-8"))


def survives(record):
    assert loads(dumps(record)) == record == from_dict(json.loads(json.dumps(to_dict(record))))
    return record


def run(operation, request):
    reply = json.loads(json.dumps(call(operation, request), allow_nan=False))
    assert reply["ok"], reply
    assert reply["operation"] == {"id": operation, "contract": 1}
    return survives(from_dict(reply["result"]))


def refused(operation, request):
    reply = call(operation, request)
    assert not reply["ok"], reply
    return reply["error"]


def near(computed, expected, tolerance):
    assert abs(computed - expected) <= tolerance, (computed, expected, tolerance)


def api(kg_m3):
    return 141.5 * 999.016 / kg_m3 - 131.5


def check_net_crude():
    cases = case("diluent")
    hand = cases["net_crude_by_hand"]
    for row in hand["cases"]:
        result = run("diluent.net_crude", {
            "gross_liquid_stb": row["gross_stb"], "water_sediment_fraction": row["water_fraction"],
            "water_sediment_basis": row["basis"], "diluent_stb": row["diluent_stb"],
            "interval_days": 1, "crude_api": None, "diluent_api": None, "volume_method": "ideal",
            **hand["errors"]})
        near(result.net_crude_stb, row["net_crude_stb"], 1e-9)
        near(result.water_sediment_stb, row["water_sediment_stb"], 1e-9)
        for part, expected in zip(result.error_parts, row["error_parts_stb"], strict=True):
            near(part.error_stb_d, expected, 1e-9)
        assert isclose(result.error_stb_d, sqrt(row["error_squared"]), rel_tol=1e-12)
        assert result.diagnostics == tuple(row["diagnostics"]), row

    # Two printed blends solved backwards: gross and diluent must return the printed crude.
    for blend in cases["shrinkage"]:
        crude, light, lost = (blend[key] for key in ("crude_m3", "diluent_m3", "shrinkage_m3"))
        result = run("diluent.net_crude", {
            "gross_liquid_stb": (crude + light - lost) / 0.6, "water_sediment_fraction": 0.4,
            "water_sediment_basis": "blend", "diluent_stb": light, "interval_days": 1,
            "crude_api": api(blend["crude_kg_m3"]), "diluent_api": api(blend["diluent_kg_m3"]),
            "volume_method": "api_12_3", **hand["errors"]})
        near(result.net_crude_stb, crude, 1.1 * blend["volume_tolerance_m3"])


def main():
    check_net_crude()


if __name__ == "__main__":
    main()
