"""Write the tables of stability.md and specs/catalog.toml that come from the operation registry.

Run ``python docs/render_stability.py`` after changing ``src/wellkit/_registry.py`` or the tier of
a module. ``tests/test_registry.py`` fails when either file is out of date.
"""

import inspect
import json
import re
from importlib import import_module
from pathlib import Path

from wellkit._registry import OPERATIONS
from wellkit._warnings import _export_stability

ROOT = Path(__file__).resolve().parents[1]
FILES = ROOT / "docs" / "stability.md", ROOT / "specs" / "catalog.toml"


def surface():
    """Module tiers, exports whose tier differs from their module, and experimental members."""
    modules = {name: import_module(f"wellkit.{name}")
               for name in dict.fromkeys(name.partition(".")[0] for name in OPERATIONS)}
    exports, members = {}, {}
    for module_name, module in modules.items():
        for export in sorted(module.__all__):
            name, tier = f"{module_name}.{export}", _export_stability(module, export)
            if tier != module.__stability__:
                exports[name] = tier
            if tier == "stable" and inspect.isclass(value := vars(module)[export]):
                members.update((f"{name}.{member}", "experimental") for member, method in inspect.getmembers(value)
                               if not member.startswith("_")
                               and getattr(method, "__stability__", None) == "experimental")
    return {name: module.__stability__ for name, module in modules.items()}, exports, members


def _policy_blocks():
    modules, exports, members = surface()
    yield "modules", ["| Module | Tier |", "| --- | --- |",
                      *(f"| `wellkit.{name}` | {tier} |" for name, tier in modules.items())]
    rows = [(name, "Stable export" if tier == "stable" else "Entire export") for name, tier in exports.items()]
    rows += [(name, "Entire member") for name in members]
    rows += [(name, option.scope) for name, operation in OPERATIONS.items() for option in operation.refuses]
    rows.sort(key=lambda row: (list(modules).index(row[0].partition(".")[0]), row[0]))
    yield "tiers", ["| API | Scope |", "| --- | --- |", *(f"| `wellkit.{name}` | {scope} |" for name, scope in rows)]


def _catalog_blocks():
    modules, exports, members = surface()
    yield "operations", ["[operations]", *(f'"{name}" = {operation.contract}' for name, operation
                                           in OPERATIONS.items() if operation.tier == "stable")]
    lines = []
    for title, table in (("modules", modules), ("exports", exports), ("members", members)):
        lines += [f"[stability.{title}]", *(f'"{name}" = "{tier}"' for name, tier in table.items()), ""]
    lines += ["[stability.options]", *(f'"{name}" = {json.dumps([option.scope for option in operation.refuses])}'
                                       for name, operation in OPERATIONS.items() if operation.refuses)]
    yield "stability", lines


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
    for path, blocks in zip(FILES, (_policy_blocks(), _catalog_blocks()), strict=True):
        yield path, render(path.read_text(encoding="utf-8"), blocks)


if __name__ == "__main__":
    for path, text in rendered():
        path.write_text(text, encoding="utf-8")
