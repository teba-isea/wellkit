"""The guides show the code and the output of their examples, and name everything that is public."""

import ast
import importlib
import importlib.util
import inspect
import re
import subprocess
import sys
from pathlib import Path

import pytest

import wellkit
from wellkit._kernels.field.show import NOTES, WARNINGS
from wellkit._table_columns import TABLES

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "docs"
API = DOCS / "python-api"
PAGES = {"production_clock": "production-clock.md", "ratio_fit": "ratio-fit.md",
         "serialize": "serialization.md", "statistical_decline": "../statistical-decline.md"}
SOURCE = Path(wellkit.__file__).parent
GONE = {"connectivity", "statistical_batch"}      # importing them says what replaced them
MODULES = sorted(path.stem for path in SOURCE.glob("*.py")
                 if not path.stem.startswith("_") and path.stem not in GONE)


def script(name):
    spec = importlib.util.spec_from_file_location(name, DOCS / f"{name}.py")
    made = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(made)
    return made


def read(path):
    return path.read_text(encoding="utf-8")


@pytest.mark.parametrize("guide", ["getting-started.md", "field-questions.md", "pump-design.md"])
def test_a_guide_shows_its_example_and_what_it_prints(guide):
    pytest.importorskip("polars")
    assert script("render_guides").rendered(guide) == read(DOCS / guide), "run python docs/render_guides.py"


@pytest.mark.parametrize("readme", ["README.md", "README.es.md"])
def test_the_readme_example_prints_what_it_shows(readme):
    pytest.importorskip("polars")
    page = read(ROOT / readme)
    code, shown = re.search(r"^```python\n(.*?)^```\n\n```text\n(.*?)^```$", page, re.DOTALL | re.MULTILINE).groups()
    result = subprocess.run([sys.executable, "-I", "-c", code], cwd=ROOT / "examples", check=False,
                            capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert result.returncode == 0, result.stderr
    assert result.stdout == shown


def test_the_workbook_is_the_one_its_script_writes():
    openpyxl = pytest.importorskip("openpyxl")
    from datetime import datetime

    book = openpyxl.load_workbook(ROOT / "examples" / "field.xlsx")
    expected = script("make_field_workbook").sheets()
    assert book.sheetnames == list(expected)
    for name, rows in expected.items():
        width = max(map(len, rows))
        saved = [[cell.date() if isinstance(cell, datetime) else cell for cell in row]
                 for row in book[name].iter_rows(values_only=True, max_col=width)]
        assert saved == [[*row, *[None] * (width - len(row))] for row in rows], name


@pytest.mark.parametrize("module", MODULES)
def test_every_public_name_is_on_the_page_of_its_module(module):
    page = read(API / PAGES.get(module, f"{module}.md"))
    names = importlib.import_module(f"wellkit.{module}").__all__
    assert [name for name in names if not re.search(rf"\b{name}\b", page)] == []


def test_the_index_and_the_status_page_know_every_module():
    index, status = read(API / "README.md"), read(DOCS / "status.md")
    assert [name for name in MODULES if f"`{name}`" not in index] == []
    marked = set(re.findall(r"^\| \[`(\w+)`\]\([^)]*\) \*\*E\*\*", index, re.MULTILINE))
    table = status.split("## Experimental", 1)[1].split("## ", 1)[0]
    whole = {name for cell in re.findall(r"^\| (.*?) \|", table, re.MULTILINE)
             for name in re.findall(r"`(\w+)`", cell) if name in MODULES}
    assert marked == whole


def _codes(path, places):
    """Constant codes given to the calls of ``places``: name -> positions of its code arguments."""
    for node in ast.walk(ast.parse(read(path))):
        if isinstance(node, ast.Call):
            name = getattr(node.func, "id", getattr(node.func, "attr", None))
            for argument in (node.args[slice(*places[name])] if name in places else ()):
                if isinstance(argument, ast.Constant) and isinstance(argument.value, str):
                    yield argument.value


def test_the_field_page_explains_every_status_and_note():
    page = read(API / "field.md")
    statuses, notes = page.split("## Status codes", 1)[1].split("## Notes", 1)
    codes = {*_codes(SOURCE / "field.py", {"_failed": (1, 2), "_short": (1, 2)}),
             *_codes(SOURCE / "_kernels/field/state.py", {"Refusal": (0, 1)}),
             *_codes(SOURCE / "_kernels/chosen_test.py", {"_rejection": (0, 1)})}
    assert len(codes) > 6
    assert sorted(code for code in codes if f"`{code}`" not in statuses) == []
    for code, meaning in NOTES.items():
        mark = " ⚠" if code in WARNINGS else ""
        assert f"| `{code}`{mark} | {meaning[0].upper()}{meaning[1:]} |" in notes


def test_the_field_page_shows_each_signature():
    from wellkit import field

    page = read(API / "field.md")
    for name in field.__all__:
        if inspect.isfunction(function := getattr(field, name)):
            first, *others = (p.name if p.default is p.empty else f"{p.name}={p.default!r}".replace("'", '"')
                              for p in inspect.signature(function).parameters.values())
            assert f"| `{name}({first}, *, {', '.join(others)})` |" in page


def test_the_tables_page_lists_every_accepted_header():
    page = read(API / "tables.md")
    for table, columns in TABLES.items():
        for column in columns:
            if column.synonyms:
                assert f"| `{table}` | `{column.name}` | {', '.join(column.synonyms)} |" in page


def test_links_between_pages_lead_somewhere():
    def anchors(path):
        found = set(re.findall(r'<a id="([^"]+)"', read(path)))
        for title in re.findall(r"^#+ (.*)$", re.sub(r"^```.*?^```", "", read(path), flags=re.DOTALL | re.MULTILINE), re.MULTILINE):
            title = re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", title).replace("`", "").lower()
            found.add(re.sub(r"[^\w\- ]", "", title).strip().replace(" ", "-"))
        return found

    broken = []
    home = "https://github.com/teba-isea/wellkit/blob/main/"
    for page in [ROOT / "README.md", ROOT / "README.es.md", ROOT / "GLOSSARY.md", *DOCS.rglob("*.md"),
                 ROOT / "mcp" / "README.md", ROOT / "mcp" / "exam" / "README.md"]:
        for link in re.findall(r"\]\(([^)\s]+)\)", read(page)):
            path, _, anchor = link.removeprefix(home).partition("#")
            if path.startswith(("http", "mailto:")):
                continue
            target = (ROOT if link.startswith(home) else page.parent) / path if path else page
            if not target.exists() or (anchor and target.suffix == ".md" and anchor not in anchors(target)):
                broken.append(f"{page.relative_to(ROOT)}: {link}")
    assert broken == []
