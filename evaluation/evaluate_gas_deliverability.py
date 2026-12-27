"""Published gas well tests through the installed API, against printed results and a simple rival.

Run with python -I against an installed wheel. The simple rival takes the flow as laminar
(n = 1 in pressure squared) through the stabilized point, or the largest rate.
"""
import json
from pathlib import Path

from wellkit import gas_deliverability as gd

CASES = Path(__file__).resolve().parents[1] / "specs/cases/gas-deliverability.json"


def flow(row):
    return None if row is None else gd.FlowPoint(
        gas_rate_mscf_day=row[0], flowing_pressure_psia=row[1], shut_in_pressure_psia=row[2])


def pseudo(row):
    return None if row is None else gd.PseudoPressurePoint(
        gas_rate_mscf_day=row[0], flowing_pseudo_pressure_psia2_cp=row[1],
        shut_in_pseudo_pressure_psia2_cp=row[2])


def main():
    print("example | form | open flow Mscf/d | printed | difference %")
    for case in json.loads(CASES.read_text(encoding="utf-8"))["published"]:
        points = tuple(map(flow, case["pressure_points"]))
        stabilized = flow(case["pressure_stabilized"])
        printed_bp = case["printed_back_pressure"]["open_flow_mscf_day"]
        printed_lit = case["printed_lit"]["open_flow_mscf_day"]
        anchor = stabilized or max(points, key=lambda p: p.gas_rate_mscf_day)
        shut_in = anchor.shut_in_pressure_psia
        rival = (anchor.gas_rate_mscf_day * shut_in**2
                 / (shut_in**2 - anchor.flowing_pressure_psia**2))
        for form, value, printed in (
                ("back pressure", gd.fit_back_pressure(
                    points, stabilized_point=stabilized).open_flow_mscf_day, printed_bp),
                ("LIT pseudo-pressure", gd.fit_laminar_turbulent(
                    tuple(map(pseudo, case["pseudo_points"])),
                    stabilized_point=pseudo(case["pseudo_stabilized"])).open_flow_mscf_day,
                 printed_lit),
                ("LIT pressure squared", gd.fit_laminar_turbulent(
                    points, stabilized_point=stabilized).open_flow_mscf_day, printed_lit),
                ("laminar rival", rival, printed_lit)):
            print(f"{case['name']} | {form} | {value:.0f} | {printed} | "
                  f"{100 * (value / printed - 1):+.1f}")


if __name__ == "__main__":
    main()
