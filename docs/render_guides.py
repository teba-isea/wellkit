"""Write the code of each example, and what it prints, into the guide that explains it.

Run ``python docs/render_guides.py`` after changing an example or an answer. An example is split
at its ``# ---`` lines. The nth ``python`` block of its guide holds the nth part, and the ``text``
block after it holds what that part prints. ``tests/test_guides.py`` fails when a guide is out of
date.
"""

import io
import re
from contextlib import redirect_stdout
from pathlib import Path

import polars as pl

ROOT = Path(__file__).resolve().parents[1]
GUIDES = {"getting-started.md": "getting_started.py", "field-questions.md": "field_questions.py",
          "pump-design.md": "pump_design.py"}
BLOCK = re.compile(r"^```python\n.*?^```\n(?:\n```text\n.*?^```\n)?", re.DOTALL | re.MULTILINE)


def parts(example):
    """[(code, what it prints)] of an example, run in order as one script."""
    source, names, made = example.read_text(encoding="utf-8"), {"__file__": str(example)}, []
    pieces = re.split(r"^(?=# --- )", source, flags=re.MULTILINE)
    with pl.Config():      # an example may change how tables print: undo it at the end
        for code in [pieces[0] + pieces[1], *pieces[2:]]:
            shown = io.StringIO()
            with redirect_stdout(shown):
                exec(compile(code, example.name, "exec"), names)
            made.append((code.strip("\n"), shown.getvalue().rstrip("\n")))
    return made


def rendered(guide):
    """The text that ``guide`` should have."""
    text = (ROOT / "docs" / guide).read_text(encoding="utf-8")
    made = parts(ROOT / "examples" / GUIDES[guide])
    if len(BLOCK.findall(text)) != len(made):
        raise SystemExit(f"{guide}: {len(BLOCK.findall(text))} python blocks for {len(made)} parts")
    blocks = iter(f"```python\n{code}\n```\n" + (f"\n```text\n{shown}\n```\n" if shown else "")
                  for code, shown in made)
    return BLOCK.sub(lambda _: next(blocks), text)


if __name__ == "__main__":
    for name in GUIDES:
        text = rendered(name)
        (ROOT / "docs" / name).write_text(text, encoding="utf-8")
