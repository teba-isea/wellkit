"""After installing petro-methods: python -I arps_monthly.py."""
from datetime import date
from petro_methods._kernels.decline.arps_monthly import Observation, fit, forecast, prepare


def main():
    observations = [
        Observation(date(2024, 2, 1), 2677.6419958899164),
        Observation(date(2024, 4, 1), 653.2356053642561),
        Observation(date(2024, 5, 1), 326.08803467783173),
    ]
    result = fit(prepare(observations))
    print(f"q0={result.model.q0_bbl_day:.12f} bbl/d; D={result.model.decline_per_day:.15f} /d")
    print(f"SSE={result.sse_bbl2:.6g} bbl^2; {result.identification}")
    print("month_end,volume_bbl,cumulative_bbl,rate_bbl_day")
    for row in forecast(result.model, as_of=date(2024, 5, 31), months=1):
        print(f"{row.month_end},{row.volume_bbl:.12f},{row.cumulative_bbl:.12f},{row.rate_bbl_day:.12f}")


if __name__ == "__main__":
    main()
