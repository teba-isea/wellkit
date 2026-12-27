"""The getting-started guide runs as shown, in both languages, against the installed Wellkit."""

import re
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXAMPLE = ROOT / "examples" / "getting_started.py"


def blocks(page, language):
    return re.findall(rf"^```{language}\n(.*?)^```$", page, re.DOTALL | re.MULTILINE)


def lines(source):
    return [line for line in source.splitlines() if line.strip()]


@pytest.fixture(scope="module")
def output(tmp_path_factory):
    pytest.importorskip("polars")  # the example builds its workbook with wellkit[tables]
    result = subprocess.run(
        [sys.executable, "-I", str(EXAMPLE)], cwd=tmp_path_factory.mktemp("guide"),
        check=False, capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert result.returncode == 0, result.stderr
    return result.stdout


@pytest.mark.parametrize("name", ("getting-started.md", "getting-started.es.md"))
def test_guide_shows_the_example_and_its_output(name, output):
    page = (ROOT / "docs" / name).read_text(encoding="utf-8")
    assert lines("".join(blocks(page, "python"))) == lines(EXAMPLE.read_text(encoding="utf-8"))
    assert "".join(blocks(page, "text")) == output


def test_guide_answers_on_the_invented_workbook(output):
    rows = [" ".join(line.split()) for line in output.splitlines()]
    # The wrong unit was planted in X-05, and it comes first among the suspect tests.
    assert "X-05 2024-12-31 oil_below_zero; outside_expected_range liquid_with_diluent 92.2 518 580" in rows
    assert any(row.startswith("X-03 ok - 2024-08-01 2024-12-29 369 262 -107 21.1 efficiency") for row in rows)
    # X-12 was closed 6 days in each of the last three months.
    assert any(row.startswith("X-12 ok -") and " -94.7 29.4 downtime " in row for row in rows)
