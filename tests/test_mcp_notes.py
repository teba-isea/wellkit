"""The notes that travel inside wellkit-mcp are those of the guides and specs of this repository."""

import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_bundled_notes_match_the_repository_docs():
    # The builder needs only Wellkit, so this runs without wellkit-mcp installed.
    spec = importlib.util.spec_from_file_location("build_notes", ROOT / "mcp" / "build_notes.py")
    build_notes = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(build_notes)
    assert build_notes.TARGET.read_text(encoding="utf-8") == build_notes.build(), (
        "run python mcp/build_notes.py")
