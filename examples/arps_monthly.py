"""Run from the checkout: PYTHONPATH=src python examples/arps_monthly.py."""
import json
from datetime import date
from pathlib import Path
from petro_methods.decline import Observation, fit, forecast, prepare


def main():
    case = json.loads((Path(__file__).resolve().parents[1] /
                       "specs/cases/arps-monthly-fit.json").read_text())
    observations = [Observation(date.fromisoformat(o["month"]), o["volume_bbl"])
                    for o in case["observations"]]
    result = fit(prepare(observations))
    print(f"q0={result.model.q0_bbl_day:.12f} bbl/d; D={result.model.decline_per_day:.15f} /d")
    print(f"SSE={result.sse_bbl2:.6g} bbl^2; {result.identification}")
    print("month_end,volume_bbl,cumulative_bbl,rate_bbl_day")
    for row in forecast(result.model, as_of=date(2024, 5, 31), months=1):
        print(f"{row.month_end},{row.volume_bbl:.12f},{row.cumulative_bbl:.12f},{row.rate_bbl_day:.12f}")


if __name__ == "__main__":
    main()
