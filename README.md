# Wellkit

**English** · [Español](https://github.com/teba-isea/wellkit/blob/main/README.es.md)

Wellkit is a Python library for petroleum engineers. It turns a workbook of well tests into answers about each well, and it calculates forecasts, fluid properties, pumps and reservoirs with published methods. Each method cites its source and states its limits.

## What it answers

| For your wells | For one calculation |
| --- | --- |
| What does each well make today, and with what range? | Decline curves and monthly forecasts |
| Which wells lost oil, and why? | Oil, gas and water properties |
| Which tests should I check? | Pump, rods, tubing and inflow |
| How much oil in the next months? | Material balance, aquifers and type curves |
| How much diluent does each well need? | Maps, patterns and waterflood |

## Install

You need Python 3.11 or later.

```sh
python -m pip install "wellkit[tables]"
```

`[tables]` adds what Wellkit needs to read your spreadsheets. Leave it out if you only use the calculations on the right.

**The questions about your wells are not in 0.9.0, the latest release on PyPI.** Until the next one, [install them from the repository](https://github.com/teba-isea/wellkit/blob/main/docs/status.md#install-the-next-release). That page also says what is experimental and what has been measured.

## Ask it from Claude

No Python needed: [connect Wellkit to Claude](https://github.com/teba-isea/wellkit/blob/main/docs/ask-from-claude.md) and ask about your workbook in your own words. Your data then reaches the company that runs the model.

## Try it in Python

Download the invented workbook [field.xlsx](https://github.com/teba-isea/wellkit/blob/main/examples/field.xlsx) and run this in the same folder:

```python
from datetime import date
from wellkit import field, tables

raw = tables.read_raw("field.xlsx", sheet="Tests", header_rows=3)
tests = tables.clean(raw, "tests", columns={"Gross (BPD)": "liquid_with_diluent_stb_day"},
                     constants={"water_cut_basis": "with_diluent", "diluent_injection": "below_pump"})
lost = field.rate_changes(tests.rows, as_of=date(2025, 1, 10), compute_missing_rates=True)
for row in lost.rows.head(3).to_dicts():
    print(f"{row['well']}: {row['change_stb_day']:+.0f} stb/d of oil, mostly from {row['main_cause']}")
```

```text
X-03: -120 stb/d of oil, mostly from efficiency
X-02: -88 stb/d of oil, mostly from efficiency
X-01: -72 stb/d of oil, mostly from efficiency
```

Wellkit does not guess. If a header, a date or a number can mean two things, it stops and names the argument that settles it. If a well has no answer, its row says why.

**Next:** [Getting started](https://github.com/teba-isea/wellkit/blob/main/docs/getting-started.md) goes step by step from this workbook to what each well makes today.

## Find what you need

- [Documentation](https://github.com/teba-isea/wellkit/blob/main/docs/index.md): guides, reference and how far to rely on each part
- [The field questions, one by one](https://github.com/teba-isea/wellkit/blob/main/docs/field-questions.md)
- [Forecast one well from its monthly volumes](https://github.com/teba-isea/wellkit/blob/main/docs/arps-monthly.md)
- [Every module](https://github.com/teba-isea/wellkit/blob/main/docs/python-api/README.md), with units and limits
- [Runnable examples](https://github.com/teba-isea/wellkit/blob/main/examples)

## Before you rely on a number

Every answer is a calculation from your data. **Stable names are not a promise of accuracy**, and the questions about a whole field are still experimental. The [status page](https://github.com/teba-isea/wellkit/blob/main/docs/status.md) says what each calculation was checked against.

## Contribute

Found a confusing input or an unexpected result? [Open an issue](https://github.com/teba-isea/wellkit/issues) with a small invented case. The [contribution guide](https://github.com/teba-isea/wellkit/blob/main/CONTRIBUTING.md) explains how a change gets in. See also the [code of conduct](https://github.com/teba-isea/wellkit/blob/main/CODE_OF_CONDUCT.md), the [security policy](https://github.com/teba-isea/wellkit/blob/main/SECURITY.md) and the [changelog](https://github.com/teba-isea/wellkit/blob/main/CHANGELOG.md).

Wellkit is licensed under the [Apache License 2.0](https://github.com/teba-isea/wellkit/blob/main/LICENSE).
