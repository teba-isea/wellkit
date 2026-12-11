# Wellkit

**English** · [Español](https://github.com/teba-isea/wellkit/blob/main/README.es.md)

Python tools for building software for wells and reservoirs. Use them to forecast production, work with maps, or calculate fluid and reservoir properties. Your application chooses the data, the model, and the assumptions; Wellkit runs the calculation.

## First forecast: how much oil might this well produce next month?

You need Python 3.11 or later. Wellkit has no required runtime dependencies.

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install wellkit
```

On Windows PowerShell, activate the environment with `.\.venv\Scripts\Activate.ps1`. In a uv project, use `uv add wellkit`. To install from Git instead, use `python -m pip install "git+https://github.com/teba-isea/wellkit.git@v0.3.2"`.

Save this as `forecast.py` and run `python forecast.py`:

```python
from datetime import date
from wellkit import decline

history = [
    decline.MonthlyVolume(month=date(2024, 2, 1), volume_bbl=2677.642),
    decline.MonthlyVolume(month=date(2024, 4, 1), volume_bbl=653.236),
    decline.MonthlyVolume(month=date(2024, 5, 1), volume_bbl=326.088),
]
fit = decline.fit_monthly(history, decline.Exponential(), stop=date(2024, 6, 1))
june = decline.forecast(fit.model, as_of=date(2024, 5, 31), months=1)[-1]
print(f"{june.volume_bbl:.2f} bbl; {june.rate_bbl_day:.2f} bbl/d at month end")
```

```text
152.01 bbl; 3.47 bbl/d at month end
```

**152.01 barrels** is the estimated total for June. **3.47 barrels per day** is the rate at the end of June, not the average rate for the month.

The data are synthetic and follow an exponential decline. We choose that model explicitly: it assumes the rate falls by the same fraction over equal intervals. March is missing, not zero. The fit uses data before June 1; the forecast starts after May 31. For your own data, [check what this fit accepts](https://github.com/teba-isea/wellkit/blob/main/docs/arps-monthly.md) before choosing a model.

## Where to go next

- **Use it.** Start from a question in the [engineering guides](https://github.com/teba-isea/wellkit/blob/main/docs/methods.md), or run the [full forecast example](https://github.com/teba-isea/wellkit/blob/main/examples/arps_monthly.py) to inspect fit diagnostics and monthly rows.
- **Look up a calculation.** The [Python API reference](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/README.md) covers the public modules, model options, units, and limits.
- **Improve it.** Show a confusing input, a missing capability, or an unexpected result with a small synthetic case. The [contribution guide](https://github.com/teba-isea/wellkit/blob/main/CONTRIBUTING.md#from-a-use-case-to-a-library-change) explains how to test an idea before adding it to the public API.

## Contributing

Read the [contribution guide](https://github.com/teba-isea/wellkit/blob/main/CONTRIBUTING.md) for contribution requirements and commit sign-off. See the [code of conduct](https://github.com/teba-isea/wellkit/blob/main/CODE_OF_CONDUCT.md) and report vulnerabilities through the [security policy](https://github.com/teba-isea/wellkit/blob/main/SECURITY.md).

## License

Wellkit is licensed under the [Apache License 2.0](https://github.com/teba-isea/wellkit/blob/main/LICENSE).
