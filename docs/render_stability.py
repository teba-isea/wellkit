"""Write the contract numbers of the operation registry into specs/catalog.toml.

Run ``python docs/render_stability.py`` after changing ``src/wellkit/_registry.py``.
``tests/test_registry.py`` fails when the file is out of date.
"""

import re
from pathlib import Path

from wellkit._registry import OPERATIONS

ROOT = Path(__file__).resolve().parents[1]
FILES = (ROOT / "specs" / "catalog.toml",)


def _catalog_blocks():
    yield "operations", ["[operations]", *(f'"{name}" = {operation.contract}'
                                           for name, operation in OPERATIONS.items())]


def render(text, blocks):
    """Replace what stands between each pair of ``begin`` and ``end`` marks."""
    for title, lines in blocks:
        pattern = re.compile(rf"(^[^\n]*begin generated {title}\b[^\n]*\n).*?(^[^\n]*end generated {title}\b)",
                             re.DOTALL | re.MULTILINE)
        text, count = pattern.subn(lambda marks: marks[1] + "\n".join(lines) + "\n" + marks[2], text)
        if count != 1:
            raise SystemExit(f"expected one block named {title}, found {count}")
    return text


def rendered():
    """Yield each file with the text it should have."""
    for path, blocks in zip(FILES, (_catalog_blocks(),), strict=True):
        yield path, render(path.read_text(encoding="utf-8"), blocks)


if __name__ == "__main__":
    for path, text in rendered():
        path.write_text(text, encoding="utf-8")
