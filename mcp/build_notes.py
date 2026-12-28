"""Write src/wellkit_mcp/notes.json from the repository's guides and specs.

The server reads no repository file, so the limits, the sources and the list of experimental operations
travel inside its package. Run this after the docs or the specs change: python mcp/build_notes.py
"""

import json
import re
from pathlib import Path

import wellkit
from wellkit._registry import OPERATIONS

ROOT = Path(__file__).resolve().parent.parent
TARGET = Path(__file__).resolve().parent / "src" / "wellkit_mcp" / "notes.json"


def sections(text):
    """(heading, body) for each ## section."""
    parts = re.split(r"^## (.*)$", text, flags=re.M)
    return [("", parts[0])] + list(zip(parts[1::2], parts[2::2]))


def plain(text):
    """Markdown links to repository files mean nothing to the client: keep their words."""
    return re.sub(r"\[([^\]]+)\]\((?!https?:)[^)]*\)", r"\1", text).strip()


def cut(text, limit):
    return text if len(text) <= limit else text[:limit].rsplit("\n", 1)[0] + "\n[cut]"


def experimental():
    """The operations that docs/status.md, the only page that says so, lists as experimental."""
    page = (ROOT / "docs" / "status.md").read_text(encoding="utf-8")
    table = page.split("## Experimental", 1)[1].split("\n## ", 1)[0]
    listed = {name for cell in re.findall(r"^\| (.*?) \|", table, flags=re.M)
              for name in re.findall(r"`([\w.]+)`", cell)}
    return [name for name in sorted(OPERATIONS) if listed & {name, *name.split(".")}]


def build():
    specs = {path.stem: path.read_text(encoding="utf-8") for path in sorted((ROOT / "specs").glob("*.md"))
             if path.stem not in ("index", "template")}
    operations = {}
    for name in sorted(OPERATIONS):
        module, _, function = name.partition(".")
        page = ROOT / "docs" / "python-api" / f"{module.replace('_', '-')}.md"
        parts = sections(page.read_text(encoding="utf-8")) if page.exists() else []
        mention = re.compile(rf"\b{function}\b")
        note = {}
        not_told = [plain(body) for heading, body in parts if "not tell" in heading.lower()]
        if not_told:
            note["does_not_tell"] = cut("\n".join(not_told), 2500)
        guide = [f"## {heading}\n{plain(body)}" for heading, body in parts
                 if heading and "not tell" not in heading.lower()
                 and (mention.search(heading) or mention.search(body))]
        if guide:
            note["guide"] = cut("\n\n".join(guide), 3500)
        used = [stem for stem, text in specs.items()
                if name in text or f"wellkit.{module}" in text and re.search(rf"`{function}\b", text)]
        sources = []
        for stem in used:
            for heading, body in sections(specs[stem]):
                if heading.lower().startswith("source"):
                    sources.append(f"specs/{stem}.md:\n{plain(body)}")
        if used:
            note["sources"] = cut("\n\n".join(sources), 3000) if sources else (
                "Contract: " + ", ".join(f"specs/{stem}.md" for stem in used))
        operations[name] = note
    texts = sorted({text for note in operations.values() for text in note.values()})
    index = {text: number for number, text in enumerate(texts)}
    operations = {name: {key: index[text] for key, text in note.items()}
                  for name, note in operations.items()}
    return json.dumps({"wellkit": wellkit.__version__, "experimental": experimental(), "operations": operations, "texts": texts},
                      ensure_ascii=False, indent=1) + "\n"


if __name__ == "__main__":
    TARGET.write_text(build(), encoding="utf-8")
