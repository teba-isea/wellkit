"""Reading files on Windows. The first tests need no Windows; the others run only there."""

import json
import os
from pathlib import Path

import pytest
from wellkit import WellkitError

from wellkit_mcp import _windows, system
from wellkit_mcp.files import Files
from wellkit_mcp.server import file_answer

windows = pytest.mark.skipif(os.name != "nt", reason="needs Windows")
ROWS = "well,date,BNPD\n{},2025-01-01,1\n"


def look(files, name):
    answer = file_answer(files, "look_at_table", {"file": name, "first_rows": 5})
    return answer["first_rows"][0]["well"] if answer["ok"] else answer["refused"]["code"]


@pytest.fixture
def folder(tmp_path):
    (tmp_path / "data" / "sub").mkdir(parents=True)
    (tmp_path / "away").mkdir()
    for path, well in (("data/f.csv", "MINE"), ("data/sub/f.csv", "SUB"), ("away/f.csv", "MARKER")):
        (tmp_path / path).write_text(ROWS.format(well), encoding="utf-8")
    return tmp_path / "data"


def test_every_system_offers_the_same_functions():
    assert all(hasattr(_windows, name) and hasattr(system, name) for name in _windows.__all__)
    if os.name != "nt":
        from wellkit_mcp import _posix
        assert _posix.__all__ == _windows.__all__


@pytest.mark.parametrize("parts", [("..", "f.csv"), ("C:", "f.csv"), ("f.csv:hidden",), ("a\\b.csv",),
                                   ("a/b.csv",), ("a\x00.csv",), ("*.csv",), ("", "f.csv"), (".", "f.csv")])
def test_a_name_that_windows_would_read_as_something_else_is_refused_before_it_is_opened(parts):
    with pytest.raises(WellkitError) as refused:
        _windows.open_file(["\\\\?\\C:\\data", "\\Device\\Disk\\data"], parts)
    assert refused.value.code == "path_refused"


def test_a_path_is_taken_literally_on_a_disk_and_on_a_share():
    assert _windows._literal("C:\\data") == "\\\\?\\C:\\data"
    assert _windows._literal("\\\\server\\share") == "\\\\?\\UNC\\server\\share"
    assert _windows._literal("\\\\?\\C:\\data") == "\\\\?\\C:\\data"
    assert _windows._under("\\\\?\\C:\\", ("a", "f.csv")) == "\\\\?\\C:\\a\\f.csv"


@windows
def test_a_file_is_read_with_either_slash_and_in_any_case(folder):
    files = Files(folder)
    assert [look(files, name) for name in ("f.csv", "F.CSV", "sub/f.csv", "sub\\f.csv")] == [
        "MINE", "MINE", "SUB", "SUB"]


@windows
def test_nothing_outside_the_folder_is_read(folder):
    import _winapi

    away = folder.parent / "away"
    _winapi.CreateJunction(str(away), str(folder / "joined"))
    try:
        os.symlink(away / "f.csv", folder / "link.csv")
    except OSError:
        pass  # a user without the right to make links
    files = Files(folder)
    for name in ("joined/f.csv", "link.csv", "..\\away\\f.csv", "../away/f.csv", str(away / "f.csv"),
                 "\\\\localhost\\c$\\f.csv", "\\\\?\\" + str(away / "f.csv"), "f.csv:hidden.csv", "NUL.csv", "sub"):
        assert look(files, name) in ("path_refused", "file_not_found"), name
    listed = file_answer(files, "list_files", {})["files"]
    assert [entry["file"] for entry in listed] == ["f.csv", "sub/f.csv"]


@windows
def test_a_folder_swapped_for_a_junction_while_it_is_read_gives_no_outside_file(folder, monkeypatch):
    import _winapi

    real = os.open

    def swapping(path, *arguments, **options):
        if str(path).endswith("\\sub\\f.csv") and not (folder / "moved").exists():
            (folder / "sub").rename(folder / "moved")
            _winapi.CreateJunction(str(folder.parent / "away"), str(folder / "sub"))
        return real(path, *arguments, **options)

    files = Files(folder)
    monkeypatch.setattr(_windows.os, "open", swapping)
    assert look(files, "sub/f.csv") == "path_refused"


@windows
def test_a_file_that_another_program_holds_says_to_close_it(folder):
    held = _windows._kernel().CreateFileW(str(folder / "f.csv"), 0x80000000, 0, None, 3, 0, None)
    try:
        answer = file_answer(Files(folder), "look_at_table", {"file": "f.csv"})
    finally:
        _windows._kernel().CloseHandle(held)
    assert answer["refused"]["code"] == "unreadable_file" and "Excel" in answer["refused"]["message"]
    assert folder.name not in json.dumps(answer["refused"])


@windows
def test_a_path_longer_than_the_old_limit_is_read(folder):
    deep = Path("\\\\?\\" + str(folder)).joinpath(*["x" * 60] * 5)
    deep.mkdir(parents=True)
    (deep / "f.csv").write_text(ROWS.format("DEEP"), encoding="utf-8")
    assert look(Files(folder), "/".join(["x" * 60] * 5) + "/f.csv") == "DEEP"


@windows
def test_a_result_is_not_read_by_its_path(folder):
    files = Files(folder)
    made = file_answer(files, "clean_table", {"file": "f.csv", "table": "tests"})
    assert made["ok"], made
    assert look(files, f"wellkit-results/{made['result_id']}/rows.csv") == "path_refused"
    assert look(files, made["result_id"]) == "MINE"


@windows
def test_a_folder_is_held_by_one_and_free_again_when_it_is_released(folder):
    held = system.lock(folder)
    assert held and system.lock(folder) is None
    system.unlock(held)
    again = system.lock(folder)
    assert again
    system.unlock(again)
