"""README quick starts run against the environment's installed Wellkit."""

import re
import subprocess
import sys
from pathlib import Path

import pytest


ROOT = Path(__file__).resolve().parents[1]
QUICKSTART = re.compile(
    r"^```python\n(?P<script>.*?)^```\n\n"
    r"^```text\n(?P<output>.*?)^```[ \t]*$",
    re.DOTALL | re.MULTILINE,
)


@pytest.mark.parametrize("readme", ("README.md", "README.es.md"))
def test_readme_forecast_quickstart(readme, tmp_path):
    match = QUICKSTART.search((ROOT / readme).read_text(encoding="utf-8"))
    assert match, f"{readme}: expected a Python example followed by its text output"

    script = tmp_path / "forecast.py"
    script.write_text(match["script"], encoding="utf-8")
    result = subprocess.run(
        [sys.executable, "-I", str(script)],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=30,
    )

    assert result.returncode == 0, f"{readme}: {result.stderr}"
    assert result.stdout == match["output"], readme
