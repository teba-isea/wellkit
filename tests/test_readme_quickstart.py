"""Run the published forecast examples against the installed Wellkit."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
QUICKSTART = re.compile(
    r"^```python\n(?P<script>(?:(?!^```).)*?)^```\n\n"
    r"^```text\n(?P<output>.*?)^```[ \t]*$",
    re.DOTALL | re.MULTILINE,
)


def run_forecast(tmp_path, source):
    script = tmp_path / "forecast.py"
    script.write_text(source, encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-I", str(script)],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )

    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.mark.parametrize("readme", ("README.md", "README.es.md"))
def test_readme_forecast_quickstart(readme, tmp_path):
    match = QUICKSTART.search((ROOT / readme).read_text(encoding="utf-8"))
    assert match, f"{readme}: expected a Python example followed by its text output"
    assert run_forecast(tmp_path, match["script"]) == match["output"]


def test_own_data_guide_holds_out_may_and_exports_full_months(tmp_path):
    text = (ROOT / "docs" / "arps-monthly.md").read_text(encoding="utf-8")
    source = text.split("```python\n", 1)[1].split("```", 1)[0]
    used, excluded, diagnostic, payload = run_forecast(tmp_path, source).splitlines()
    assert used == "Used months 2024-02-01 2024-03-01 2024-04-01"
    assert excluded == "Excluded months 2024-01-01 2024-05-01"
    assert diagnostic == "Identification zero_boundary"
    # Constant 10 bbl/d for 31 days in May and 30 days in June.
    assert json.loads(payload) == [
        {
            "month_end": "2024-05-31",
            "volume_bbl": 310,
            "cumulative_bbl": 310,
            "rate_bbl_day": 10,
        },
        {
            "month_end": "2024-06-30",
            "volume_bbl": 300,
            "cumulative_bbl": 610,
            "rate_bbl_day": 10,
        },
    ]


def test_api_index_serializes_each_projected_row(tmp_path):
    page = (ROOT / "docs/python-api/README.md").read_text(encoding="utf-8")
    source = page.split("```python\n", 1)[1].split("```", 1)[0]
    envelope = json.loads(run_forecast(tmp_path, source + "\nprint(payload)\n"))
    assert envelope["type"] == "tuple"
    (row,) = envelope["data"]
    assert row["type"] == "decline.ForecastRow"
    june = row["data"]
    assert june["month_end"] == "2024-06-30"
    assert june["volume_bbl"] == june["cumulative_bbl"]
    assert round(june["volume_bbl"], 2) == 152.01


def test_forecast_example_distinguishes_a_leading_gap_from_an_excluded_month(tmp_path):
    source = (ROOT / "examples/production_forecast.py").read_text(encoding="utf-8")
    lines = run_forecast(tmp_path, source).splitlines()
    assert "Excluded months 2024-04-01" in lines
    assert "Missing months before first observation 1" in lines
    assert "Internal gaps 0" in lines
    assert "Months since last observation 0" in lines
    assert "Last observed minus fitted +0.00 bbl" in lines
    assert "Scale factor 1.00" in lines
    assert "April fitted, rescaled, persistence (bbl) 300.00 300.00 300.00" in lines
    assert "April forecast minus observed: +25.00 bbl" in lines


def test_comparison_reference_projects_after_an_unreported_january(tmp_path):
    page = (ROOT / "docs/python-api/production.md").read_text(encoding="utf-8")
    section = page.split("## How much does the last reported volume", 1)[1]
    match = QUICKSTART.search(section)
    assert match
    assert run_forecast(tmp_path, match["script"]) == match["output"]
