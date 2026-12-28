"""wellkit.tables: reading, matching and cleaning, on invented data only."""

import hashlib
import os
import subprocess
import sys
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path

import pytest

from wellkit import WellkitError, tables

pl = pytest.importorskip("polars")
pytest.importorskip("python_calamine")
openpyxl = pytest.importorskip("openpyxl")
from ._tables_replay import check_replay  # noqa: E402

UTC = timezone.utc


def book(path, rows, merged=(), sheet="S"):
    workbook = openpyxl.Workbook()
    page = workbook.active
    page.title = sheet
    for row in rows:
        page.append(row)
    for cells in merged:
        page.merge_cells(cells)
    workbook.save(path)
    return path


def text_file(path, text):
    path.write_text(text, encoding="utf-8", newline="")
    return path


def raw_csv(tmp_path, text, **options):
    return tables.read_raw(text_file(tmp_path / "data.csv", text), separator=";", **options)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(tmp_path, text, table="tests", **options):
    """Clean a ``;`` separated text, checking the row count, the log replay and the source."""
    path = text_file(tmp_path / "data.csv", text)
    before = digest(path)
    raw = tables.read_raw(path, separator=";")
    cleaned = tables.clean(raw, table, **options)
    counts = cleaned.counts
    assert counts["rows_read"] == counts["accepted"] + counts["set_aside"] == raw.collect().height
    assert cleaned.rows.height == counts["accepted"] and cleaned.set_aside.height == counts["set_aside"]
    check_replay(tables, raw, table, cleaned)
    assert digest(path) == before
    return cleaned


def values(cleaned, column):
    return cleaned.rows[column].to_list()


def reasons(cleaned):
    return dict(zip(cleaned.set_aside["source_row"], cleaned.set_aside["reason"]))


# The workbook of the first page of the docs.

def field_workbook(path):
    return book(path, [
        ["REPORTE DE PRUEBAS (inventado)"],
        [],
        ["Pozo", "Fecha", "Neta (BPD)", "Bruta (BPD)", "AyS %", "RPM", "PIP (psig)", "Observación"],
        ["ZZ-05", datetime(2025, 1, 3), 120, "200,5", "35,5%", 180, "450", "ok"],
        ["ZZ-05", "25/01/2025", "1.234,5", 210, 36, "27 ,4", "s/d", None],
        ["ZZ-06", "03/02/2025", 100, 150, 30, "200/210", 400, None],
        ["ZZ-07", "07/01/2025", 0, 150, 30, 200, 400, None],
        ["TOTAL", None, 1454.5, 710.5, None, None, None, None],
        ["ZZ-05", datetime(2025, 1, 3), 120, "200,5", "35,5%", 180, "450", "printed twice"],
        [],
    ], sheet="Pruebas")


def test_the_usual_order_of_the_page_runs_on_a_messy_workbook(tmp_path, monkeypatch, capsys):
    page = (Path(__file__).parent.parent / "docs" / "python-api" / "tables.md").read_text(encoding="utf-8")
    lines = page.split("## The usual order", 1)[1].split("```python\n", 1)[1].split("```", 1)[0]
    lines = lines.replace('"Tests"', '"Pruebas"').replace("Gross (BPD)", "Bruta (BPD)")
    field_workbook(tmp_path / "field.xlsx")
    monkeypatch.chdir(tmp_path)
    exec(compile(lines, "docs/python-api/tables.md", "exec"), {})
    shown = capsys.readouterr().out
    assert "6 rows read: 3 accepted, 3 set aside" in shown


def test_the_first_page_lines(tmp_path, capsys):
    path = field_workbook(tmp_path / "field.xlsx")
    before = digest(path)

    raw = tables.read_raw(path, sheet="Pruebas", header_rows=3)
    print(tables.match_columns(raw, "tests"))
    tests = tables.clean(raw, "tests", columns={"Bruta (BPD)": "liquid_with_diluent_stb_day"},
                         constants={"water_cut_basis": "with_diluent", "diluent_injection": "below_pump"})
    print(tests)

    shown = capsys.readouterr().out
    assert "6 rows read: 3 accepted, 3 set aside" in shown and "headers not used: 'Observación'" in shown
    assert reasons(tests) == {6: "speed_rpm:not_a_number", 8: "total_row", 9: "repeated_row_other_columns_differ: 'Observación'"}
    assert values(tests, "date") == [date(2025, 1, 3), date(2025, 1, 25), date(2025, 1, 7)]
    assert values(tests, "oil_rate_stb_day") == [120.0, 1234.5, 0.0]  # zero stays zero
    assert values(tests, "water_cut") == [0.355, 0.36, 0.3]
    assert values(tests, "speed_rpm") == [180.0, 27.4, 200.0]
    assert values(tests, "intake_pressure_psi") == [450.0, None, 400.0]
    assert values(tests, "pressure_basis") == ["gauge"] * 3
    assert values(tests, "computed") == [None] * 3
    # A row set aside keeps every cell it had.
    assert tests.set_aside.filter(pl.col("source_row") == 6)["RPM"].item() == "200/210"
    check_replay(tables, raw, "tests", tests)
    assert digest(path) == before


# Catalogue of disorder: cells.

HEAD = "Pozo;Fecha;Neta (BPD);RPM;Obs\n"
OK = "A;13/01/2025;10;100;\n"


@pytest.mark.parametrize("cell", ["1450/1210", "55/45", "40-450", "125-60", "6.5/8", "2471,30 MD", "panel", "v",
                                  "#REF!", "1.1/2", "125, 130", "1 450"])
def test_a_cell_that_is_not_one_number_sets_its_row_aside(tmp_path, cell):
    cleaned = run(tmp_path, HEAD + OK + f"B;13/01/2025;{cell};100;\n")
    assert reasons(cleaned) == {3: "oil_rate_stb_day:not_a_number"}
    assert cleaned.set_aside["Neta (BPD)"].item() == cell


def test_unreadable_can_blank_an_optional_cell_and_log_it(tmp_path):
    cleaned = run(tmp_path, HEAD + OK + "B;13/01/2025;roto;100;\n", unreadable="blank")
    assert values(cleaned, "oil_rate_stb_day") == [10.0, None]
    line = cleaned.changes.filter(pl.col("rule") == "unreadable_blanked").row(0, named=True)
    assert (line["source_row"], line["header"], line["old"], line["new"]) == (3, "Neta (BPD)", "roto", None)


def test_a_required_cell_cannot_be_blanked(tmp_path):
    cleaned = run(tmp_path, HEAD + OK + "B;mañana;5;100;\n;14/01/2025;5;100;\n", unreadable="blank")
    assert reasons(cleaned) == {3: "date:not_a_date", 4: "well:missing"}


@pytest.mark.parametrize("marker", ["-", "--", "N/A", "ND", "x", "S/D", "n/d", "null", "  "])
def test_placeholders_for_missing(tmp_path, marker):
    cleaned = run(tmp_path, HEAD + OK + f"B;13/01/2025;{marker};100;\n")
    assert values(cleaned, "oil_rate_stb_day") == [10.0, None]
    lines = cleaned.changes.filter(pl.col("rule") == "missing_marker")
    assert lines["old"].to_list() == [marker] and lines["new"].to_list() == [None]


def test_numbers_stored_as_text_decimal_commas_and_spaces(tmp_path):
    cleaned = run(tmp_path, HEAD + "A;13/01/2025;415;27 ,4;\nB;13/01/2025;318, 6;1.180;\n")
    assert values(cleaned, "oil_rate_stb_day") == [415.0, 318.6]
    assert values(cleaned, "speed_rpm") == [27.4, 1180.0]
    traced = cleaned.changes.filter(pl.col("source_row").is_not_null())
    assert sorted(zip(traced["old"], traced["new"], traced["rule"])) == [
        ("1.180", "1180.0", "thousands_separator"), ("27 ,4", "27.4", "spaces_in_number"),
        ("318, 6", "318.6", "spaces_in_number")]


def test_number_cells_are_never_read_as_text(tmp_path):
    path = book(tmp_path / "n.xlsx", [["Pozo", "Fecha", "Neta (BPD)", "RPM"],
                                      [7, datetime(2025, 1, 13), 1.234, "1.234"],
                                      [8.0, datetime(2025, 1, 13), 2, "10,5"]])
    cleaned = tables.clean(tables.read_raw(path), "tests")
    assert values(cleaned, "oil_rate_stb_day") == [1.234, 2.0]  # the number cell is 1.234
    assert values(cleaned, "speed_rpm") == [1234.0, 10.5]  # the text is 1234 beside a decimal comma
    assert values(cleaned, "well") == ["7", "8"]


def test_a_well_code_that_excel_turned_into_a_date_is_not_a_name(tmp_path):
    path = book(tmp_path / "d.xlsx", [["Pozo", "Fecha", "RPM"], [datetime(2025, 1, 12), datetime(2025, 1, 13), 1],
                                      [True, datetime(2025, 1, 13), 1], ["A", datetime(2025, 1, 13), 1]])
    cleaned = tables.clean(tables.read_raw(path), "tests")
    assert reasons(cleaned) == {2: "well:not_text", 3: "well:not_text"}
    empty = tables.clean(raw_csv(tmp_path, "Pozo;Fecha\n"), "tests")
    assert empty.counts["rows_read"] == 0 and empty.rows.columns == ["source", "source_row", "well", "date", "computed"]


def test_spanish_times_and_text_dates(tmp_path):
    cleaned = run(tmp_path, "Pozo;Fecha hora;RPM\n"
                  "A;07/03/2025 7:40:00 p.\u00a0m.;1\nA;13/03/2025 7:40 a. m.;2\nA;14-mar-2025 12:00 a.m.;3\n"
                  "A;15 de marzo de 2025 12:00 pm;4\nA;2025-03-16T08:00:00Z;5\nA;2025-03-17 08:00-04:00;6\n",
                  "readings", time_zone="America/Caracas")
    assert values(cleaned, "time") == [datetime(2025, *when, tzinfo=UTC) for when in
                                       [(3, 7, 23, 40), (3, 13, 11, 40), (3, 14, 4), (3, 15, 16), (3, 16, 8), (3, 17, 12)]]


def test_clock_times_that_do_not_exist_or_happen_twice(tmp_path):
    cleaned = run(tmp_path, "Pozo;Fecha hora;RPM\nA;2025-03-09 02:30;1\nA;2025-11-02 01:30;1\nA;2025-11-02 03:00;1\n"
                  "A;2025-11-03 25:00;1\n", "readings", time_zone="America/New_York")
    assert reasons(cleaned) == {2: "time:does_not_exist", 3: "time:happens_twice", 5: "time:not_a_date"}


def test_a_date_without_a_clock_is_never_midnight(tmp_path):
    written = "Pozo;Fecha;RPM\nA;13/01/2025;1\nA;14/01/2025;2\n"
    with pytest.raises(WellkitError, match="time_of_day_required.*'time_of_day'.*constants="):
        run(tmp_path, written, "readings", time_zone="UTC")
    with pytest.raises(WellkitError, match="time_of_day_required"):
        run(tmp_path, "Pozo;Fecha;RPM\nA;45123;1\n", "readings", dates="excel_serial", time_zone="UTC")
    stated = run(tmp_path, written + "A;15/01/2025 06:30;3\n", "readings", constants={"time_of_day": "12:00"},
                 time_zone="UTC")
    assert [t.strftime("%d %H:%M") for t in stated.rows["time"]] == ["13 12:00", "14 12:00", "15 06:30"]
    assert stated.rows["computed"].to_list() == ["time", "time", None]
    assert stated.counts["rules"]["time_of_day_constant"] == 2


def test_an_hour_column_is_joined_to_the_date(tmp_path):
    sheet = book(tmp_path / "h.xlsx", [["Pozo", "Fecha", "Hora", "RPM"],
                                         ["A", datetime(2025, 1, 13), time(9, 15), 1],
                                         ["A", datetime(2025, 1, 14), "0:00", 2],
                                         ["A", "15/01/2025", "23:59:30", 3],
                                         ["A", datetime(2025, 1, 16), None, 4],
                                         ["A", "17/01/2025 08:00", "09:00", 5]])
    raw = tables.read_raw(sheet)
    cleaned = tables.clean(raw, "readings", columns={"Hora": "time_of_day"}, time_zone="UTC")
    assert [t.strftime("%d %H:%M:%S") for t in cleaned.rows["time"]] == ["13 09:15:00", "14 00:00:00", "15 23:59:30"]
    assert sorted(reasons(cleaned)) == [5, 6]


def test_a_month_takes_one_date_and_a_repeat_says_what_differs(tmp_path):
    with pytest.raises(WellkitError, match="several_dates_in_month.*'A' in 2025-01"):
        run(tmp_path, "Pozo;Fecha;Neta (STB)\nA;13/01/2025;1\nA;14/01/2025;1\n", "monthly")
    one = run(tmp_path, "Pozo;Fecha;Neta (BPD);Arena\nA;13/01/2025;1;no\nA;13/01/2025;1;mucha\n")
    assert one.rows.height == 1
    assert reasons(one) == {3: "repeated_row_other_columns_differ: 'Arena'"} and "'Arena'" in str(one)


def test_an_unused_alias_and_a_leftover_folder_are_named(tmp_path):
    written = "Pozo;Fecha;RPM\nA;13/01/2025;1\n"
    cleaned = run(tmp_path, written, aliases={"A": "A-1", "Z9": "Z-9"})
    assert cleaned.counts["unused_aliases"] == ["Z9"] and "'Z9'" in str(cleaned)
    (tmp_path / "out.partial").mkdir()
    with pytest.raises(WellkitError, match="interrupted"):
        run(tmp_path, written, into=tmp_path / "out")


def test_dates_serials_and_date_with_time(tmp_path):
    cleaned = run(tmp_path, HEAD + "A;45123;1;1;\nB;13/03/2025 17:00;1;1;\nC;13/03/31;1;1;\n",
                  dates=("dmy", "excel_serial"))
    assert values(cleaned, "date") == [date(2023, 7, 16), date(2025, 3, 13)]
    assert reasons(cleaned) == {4: "date:two_digit_year"}
    assert cleaned.counts["rules"]["time_of_day_dropped"] == 1
    later = run(tmp_path, HEAD + "A;07/03/31;1;1;\n", dates=("dmy", "20yy"))
    assert values(later, "date") == [date(2031, 3, 7)]


def test_impossible_dates_and_values(tmp_path):
    cleaned = run(tmp_path, HEAD + OK + "B;31/02/2025;1;1;\nC;13/01/0025;1;1;\nD;13/01/2025;-1;1;\n")
    assert reasons(cleaned) == {3: "date:not_a_date", 4: "date:outside_1900_2100", 5: "oil_rate_stb_day:below_lowest"}


def test_percent_text_and_percent_stored_as_a_fraction(tmp_path):
    text = "Pozo;Fecha;AyS %\nA;13/01/2025;42.7%\nB;13/01/2025;37.0\nC;13/01/2025;101\n"
    cleaned = run(tmp_path, text)
    assert values(cleaned, "water_cut") == [42.7 / 100, 37.0 / 100]
    assert reasons(cleaned) == {4: "water_cut:above_highest"}
    path = book(tmp_path / "p.xlsx", [["Pozo", "Fecha", "AyS %"], ["A", datetime(2025, 1, 13), 0.37],
                                      ["B", datetime(2025, 1, 13), 0.5]])
    raw = tables.read_raw(path)
    with pytest.raises(WellkitError, match="unit_contradicted"):
        tables.clean(raw, "tests")
    assert values(tables.clean(raw, "tests", units={"AyS %": "fraction"}), "water_cut") == [0.37, 0.5]
    assert values(tables.clean(raw, "tests", units={"AyS %": "percent"}), "water_cut") == [0.0037, 0.005]


def test_a_percent_column_that_mixes_fractions_and_percentages_is_a_doubt(tmp_path):
    written = "Pozo;Fecha;AyS %\nA;13/01/2025;0,37\nB;13/01/2025;37\nC;13/01/2025;1\nD;13/01/2025;0\nE;13/01/2025;0,5%\n"
    for units in (None, {"AyS %": "%"}):
        with pytest.raises(WellkitError, match="mixed_percent.*2 cell.*rows 2, 4.*1 above 1.*row 3.*percent_above_one.*correct them in a copy.*None"):
            run(tmp_path, written, units=units)
    said = run(tmp_path, written, units={"AyS %": "percent"})
    assert values(said, "water_cut") == [0.0037, 0.37, 0.01, 0.0, 0.005]


def test_separators_open_groups_and_field_units(tmp_path):
    path = text_file(tmp_path / "s.csv", "Pozo;Fecha;RPM\nA;13/01/2025;1\n")
    with pytest.raises(WellkitError, match="say separator=';'"):
        tables.read_raw(path)
    with pytest.raises(WellkitError, match="say separator=';'"):
        tables.read_raw(text_file(tmp_path / "c.csv", "well;date;Net, BPD\nA;2025-01-13;1\n"))
    # A ";" outside quotes could also be the separator, so the person says which; a quoted one cannot.
    both = text_file(tmp_path / "n.csv", "well,date,Obs; note\nA,2025-01-13,1\n")
    with pytest.raises(WellkitError, match="separator=','"):
        tables.read_raw(both)
    assert tables.read_raw(both, separator=",").collect_schema().names()[2:] == ["well", "date", "Obs; note"]
    tables.read_raw(text_file(tmp_path / "q.csv", 'well,date,"Obs; note"\nA,2025-01-13,1\n'))
    tabbed = text_file(tmp_path / "s.tsv", "Pozo\tFecha\tRPM\nA\t13/01/2025\t1\n")
    assert tables.clean(tables.read_raw(tabbed), "tests").rows.height == 1
    with pytest.raises(WellkitError, match="carriage return"):
        tables.read_raw(text_file(tmp_path / "m.csv", "Pozo,Fecha\rA,13/01/2025\r"))
    sheet = book(tmp_path / "g.xlsx", [["", "", "AGUA", "", ""], ["Pozo", "Fecha", "BPD", "BNPD", "RPM"],
                                       ["A", datetime(2025, 1, 13), 9, 2, 1]])
    raw = tables.read_raw(sheet, header_rows=(1, 2))
    assert raw.collect_schema().names()[2:] == ["Pozo", "Fecha", "AGUA / BPD", "AGUA? / BNPD", "AGUA? / RPM"]
    seen = tables.match_columns(raw, "tests")
    assert seen.filter(pl.col("header") == "AGUA? / BNPD")["status"].item() == "ambiguous"
    fields = tables.match_columns(raw_csv(tmp_path, "Pozo;RGP (PCN/BBL);Gas (MPCPD);Delta (BPD/RPM);NF (ft)\n"), "readings")
    assert "unit_wrong" not in fields["status"].to_list()
    months = tables.match_columns(raw_csv(tmp_path, "Pozo;Neta (BN);Dias Prod\n"), "monthly")
    assert months["status"].to_list() == ["ok", "ok", "ok"]


def test_a_pandas_table_that_cannot_be_read_says_so():
    pandas = pytest.importorskip("pandas")
    with pytest.raises(WellkitError, match="cannot be read from pandas"):
        tables.match_columns(pandas.DataFrame({"Pozo": [1, "2,5"]}), "tests")


def test_a_stated_mixed_percent_column_is_converted_cell_by_cell_and_logged(tmp_path):
    written = "Pozo;Fecha;AyS %\nA;13/01/2025;0,37\nB;13/01/2025;37\nC;13/01/2025;1\nD;13/01/2025;0\nE;13/01/2025;0,5%\n"
    said = run(tmp_path, written, units={"AyS %": "percent_above_one"})
    assert values(said, "water_cut") == [0.37, 0.37, 1.0, 0.0, 0.005]
    logged = said.changes.filter(pl.col("rule") == "percent_above_one / 100")
    assert logged["source_row"].to_list() == [3] and logged["new"].to_list() == ["0.37"]
    assert said.counts["rules"]["percent_above_one read as fraction"] == 2
    assert "percent_above_one" in str(said)


def test_repeats_with_unread_nested_columns_are_compared_as_they_are():
    for first, second in (([1], [2]), ({"a": 1}, {"a": 2}), (b"\xff", b"\xfe"), (timedelta(1), timedelta(2))):
        for extra, reason in (((first, second), "repeated_row_other_columns_differ: 'extra'"),
                              ((first, first), "repeated_row")):
            table = pl.DataFrame({"well": ["A", "A"], "date": [date(2025, 3, 2)] * 2, "RPM": [1, 1],
                                  "extra": list(extra)})
            assert tables.clean(table, "tests").set_aside["reason"].to_list() == [reason]


def test_a_pump_run_without_a_constant_and_values_from_constants_stay(tmp_path):
    pumps = run(tmp_path, "Pozo;installed_on;desplazamiento (bbl/d/rpm)\nA;13/01/2025;0,5\nA;13/06/2025;\n", "pumps")
    assert values(pumps, "installed_on") == [date(2025, 1, 13), date(2025, 6, 13)]
    wells = run(tmp_path, "Pozo\nA\nB\n", "wells", constants={"crude_api": 14})
    assert wells.rows.height == 2
    tests = run(tmp_path, "Pozo;Fecha\nA;13/01/2025\n", constants={"speed_rpm": 100})
    assert tests.rows.height == 1
    labelled = run(tmp_path, "Pozo;Fecha\nA;13/01/2025\n", constants={"diluent_injection": "below_pump"})
    assert reasons(labelled) == {2: "no_values"}


def test_a_typed_hour_of_another_day_and_a_stray_date(tmp_path):
    sheet = book(tmp_path / "h.xlsx", [["Pozo", "Fecha", "Hora", "RPM"],
                                       ["A", datetime(2025, 3, 2), datetime(2025, 3, 9, 7), 1],
                                       ["B", datetime(2025, 3, 2), datetime(2025, 3, 2, 7), 1],
                                       ["C", datetime(2025, 3, 2), time(7, 30), 1]])
    cleaned = tables.clean(tables.read_raw(sheet), "readings", columns={"Hora": "time_of_day"}, time_zone="UTC")
    assert reasons(cleaned) == {2: "time:two_clocks"}
    stray = "Pozo;Fecha;RPM\nA;13/01/2025 10:00;1\nA;14/01/2025;2\n"
    with pytest.raises(WellkitError, match="without_hour='set_aside'"):
        run(tmp_path, stray, "readings", time_zone="UTC")
    kept = run(tmp_path, stray, "readings", time_zone="UTC", without_hour="set_aside")
    assert reasons(kept) == {3: "time:no_time_of_day"} and kept.rows.height == 1


def test_a_month_with_a_second_date_is_refused_even_if_that_row_is_unreadable(tmp_path):
    with pytest.raises(WellkitError, match="several_dates_in_month"):
        run(tmp_path, "Pozo;Fecha;Neta (STB)\nA;01/01/2025;5\nA;31/01/2025;abc\n", "monthly")


def test_an_interrupted_write_leaves_no_partial_folder(tmp_path, monkeypatch):
    from wellkit._kernels.tables import clean as kernel

    calls = []

    def interrupted(*args, **options):
        raise KeyboardInterrupt

    def removal(folder, **options):
        calls.append(folder)
        if len(calls) == 1:
            raise KeyboardInterrupt  # the second Ctrl-C arrives during the cleanup
        real(folder, **options)

    real = kernel.rmtree
    monkeypatch.setattr(pl.LazyFrame, "sink_parquet", interrupted)
    monkeypatch.setattr(kernel, "rmtree", removal)
    raw = tables.read_raw(text_file(tmp_path / "a.csv", "Pozo,Fecha,RPM\nA,13/01/2025,1\n"))
    with pytest.raises(KeyboardInterrupt):
        tables.clean(raw, "tests", into=tmp_path / "out")
    assert not (tmp_path / "out.partial").exists() and len(calls) == 2


def test_names_with_brackets_and_wildcards_are_taken_literally(tmp_path):
    folder, sibling = tmp_path / "Datos [2025]", tmp_path / "Datos 2"
    for made, well in ((folder, "MINE"), (sibling, "OTHER")):
        made.mkdir()
        (made / "f.csv").write_text(f"well,date,RPM\n{well},2025-01-13,1\n", encoding="utf-8")
    names = ["a[1].csv", "a{1,2}.csv"] + (["a?.csv", "a*.csv"] if os.name != "nt" else [])  # no such names on Windows
    for day, name in enumerate(names, 1):
        (folder / name).write_text(f"well,date,RPM\nMINE,2025-01-0{day},1\n", encoding="utf-8")
    for name in ("a1.csv", "a12.csv"):
        (folder / name).write_text("well,date,RPM\nOTHER,2025-01-13,1\n", encoding="utf-8")
    for name in ("f.csv", *names):
        raw = tables.read_raw(folder / name)
        assert raw.collect()["well"].to_list() == ["MINE"], name
    pl.DataFrame({"well": ["OTHER"]}).write_parquet(folder / "p1.parquet")
    pl.DataFrame({"well": ["MINE"]}).write_parquet(folder / "p[1].parquet")
    assert tables.read_raw(folder / "p[1].parquet").collect()["well"].to_list() == ["MINE"]
    tables.clean(tables.read_raw(folder / "a1.csv"), "tests", into=folder / "run1")
    cleaned = tables.clean(tables.read_raw(folder / "f.csv"), "tests", into=folder / "run[1]")
    assert cleaned.rows.collect()["well"].to_list() == ["MINE"]


def test_percent_above_one_needs_a_quantity_that_cannot_exceed_one(tmp_path):
    raw = raw_csv(tmp_path, "Pozo;Fecha;volumetric efficiency\nA;13/01/2025;105\n")
    with pytest.raises(WellkitError, match="unit_wrong.*can exceed 1"):
        tables.clean(raw, "tests", units={"volumetric efficiency": "percent_above_one"})
    with pytest.raises(WellkitError, match="table must be one of"):
        tables.clean(raw, ["tests"])


def test_yes_no_and_choices(tmp_path):
    cleaned = run(tmp_path, "Pozo;Fecha;Valida;diluent_injection\nA;13/01/2025;SI;Below_Pump\n"
                  "B;13/01/2025;no;above_pump\nC;13/01/2025;-;\nD;13/01/2025;quizá;\nE;13/01/2025;si;beside\n")
    assert values(cleaned, "valid") == [True, False]
    assert values(cleaned, "diluent_injection") == ["below_pump", "above_pump"]
    assert reasons(cleaned) == {4: "no_values", 5: "valid:not_a_choice", 6: "diluent_injection:not_a_choice"}
    asked = run(tmp_path, "Pozo;Fecha;Valida;RPM\nA;13/01/2025;x;1\nB;13/01/2025;-;1\n")
    assert reasons(asked) == {2: "valid:not_a_choice"} and values(asked, "valid") == [None]


def test_spaces_suffixes_aliases_and_well_names(tmp_path):
    cleaned = run(tmp_path, HEAD + " KQ-31 ;13/01/2025;1;1;\nKQ   32;13/01/2025;1;1;\nKX2-07 (2);13/01/2025;1;1;\n"
                  "q7;13/01/2025;1;1;\n", aliases={"q7": "Q-07"})
    assert values(cleaned, "well") == ["KQ-31", "KQ 32", "KX2-07 (2)", "Q-07"]
    alias = cleaned.changes.filter(pl.col("rule") == "alias").row(0, named=True)
    assert (alias["old"], alias["new"], alias["cells"]) == ("q7", "Q-07", 1)
    found = tables.match_wells(["X5", "X-05", "x 5", "KX2-07 (2)", "M-1", "1-12"], ["X-05", "KX2-07", "M-01", "M1", "11-2"])
    assert dict(zip(found["name"], found["status"])) == {"X5": "proposed", "X-05": "same", "x 5": "proposed",
                                                         "KX2-07 (2)": "no_match", "M-1": "conflict", "1-12": "no_match"}


def test_totals_blank_rows_repeated_headers_and_duplicates(tmp_path):
    cleaned = run(tmp_path, HEAD + OK + "Total;;57;;\nSubtotal pad;13/01/2025;57;;\nPozo;Fecha;Neta (BPD);RPM;\n"
                  "19;;300;;\n;;;;Fuente: inventada\n \n;; ;;\n" + OK
                  + "B;13/01/2025;1;1;\nB;13/01/2025;2;1;\nC;13/01/2025;3;1;total del día\n")
    found = reasons(cleaned)
    assert found[3] == found[4] == "total_row"
    assert found[5].startswith("date:not_a_date")
    assert found[6] == "date:missing"
    assert found[7] == "blank_row"
    assert found[10] == "repeated_row"
    assert found[11] == found[12] == "conflicting_rows"
    assert values(cleaned, "well") == ["A", "C"]


# Catalogue of disorder: headers and layout.

def test_merged_titles_double_headers_and_side_by_side_tables(tmp_path):
    path = book(tmp_path / "h.xlsx", [
        ["REGISTRO (inventado)", None, None, None, None, None, None],
        [None, None, "CABEZAL", None, None, None, "OTRA TABLA"],
        ["Pozo", "Fecha", "MARCA", "RPM", None, None, "Pozo"],
        ["A", datetime(2025, 1, 13), "ACME", 100, "pad 1", None, "Z"],
        ["B", datetime(2025, 1, 14), "ACME", 110, None, None, None],
    ], merged=("A1:G1", "C2:D2"))
    raw = tables.read_raw(path, header_rows=(2, 3), cells="A:E")
    assert raw.collect_schema().names()[2:] == ["Pozo", "Fecha", "CABEZAL / MARCA", "CABEZAL / RPM", "[E]"]
    with pytest.raises(WellkitError, match="group above"):
        tables.clean(raw, "tests")
    cleaned = tables.clean(raw, "tests", columns={"CABEZAL / RPM": "speed_rpm"})
    assert values(cleaned, "speed_rpm") == [100.0, 110.0]
    other = tables.read_raw(path, header_rows=3, cells="G:G")
    assert other.collect().to_dicts() == [{"source": "h.xlsx#S", "source_row": 4, "Pozo": "Z"}]


def test_repeated_blank_and_broken_headers(tmp_path):
    raw = raw_csv(tmp_path, '"  RPM";"NF\n (PIES)";Qo (BPD);Qo (BPD);;Pozo\n1;2;3;4;5;A\n')
    assert raw.collect_schema().names()[2:] == ["RPM", "NF (PIES)", "Qo (BPD) [C]", "Qo (BPD) [D]", "[E]", "Pozo"]
    raw = raw_csv(tmp_path, "Pozo;Fecha;MARCA;MARCA;Neta (BPD);Neta (BPD);COMENTARIO\nA;13/01/2025;a;b;1;2;c\n")
    assert raw.collect_schema().names()[4:6] == ["MARCA [C]", "MARCA [D]"]
    with pytest.raises(WellkitError, match="all give oil_rate_stb_day"):
        tables.clean(raw, "tests")
    cleaned = tables.clean(raw, "tests", columns={"Neta (BPD) [E]": None})
    assert values(cleaned, "oil_rate_stb_day") == [2.0]
    assert "'COMENTARIO'" in str(cleaned)


def test_excel_errors_formulas_and_blank_templates(tmp_path):
    path = book(tmp_path / "e.xlsx", [["Pozo", "Fecha", "RPM"], ["A", datetime(2025, 1, 13), "#REF!"],
                                      [" ", " ", " "], ["=A2", None, None]])
    cleaned = tables.clean(tables.read_raw(path), "tests")
    # An Excel error and a formula never calculated arrive blank: a stated limit of the reader.
    assert reasons(cleaned) == {2: "no_values"}
    assert cleaned.counts["rows_read"] == 1


# Every file-level doubt is refused, and the argument it names settles it.

WELL = "Pozo;Fecha"
DOUBTS = [
    (WELL + ";Bruta (BPD)\nA;13/01/2025;1\n", "ambiguous", {"columns": {"Bruta (BPD)": "liquid_with_diluent_stb_day"}}),
    (WELL + ";Neta (BPD);BOPD\nA;13/01/2025;1;2\n", "all give", {"columns": {"BOPD": None}}),
    (WELL + ";Neta\nA;13/01/2025;1\n", "unit_missing", {"units": {"Neta": "bpd"}}),
    (WELL + ";Neta (BPPD)\nA;13/01/2025;1\n", "unit_wrong", {"units": {"Neta (BPPD)": "bpd"}}),
    (WELL + ";RPM (psi)\nA;13/01/2025;1\n", "unit_wrong", {"units": {"RPM (psi)": "rpm"}}),
    (WELL + " (arranque)\nA;13/01/2025\n", "remark", {"columns": {"Fecha (arranque)": "date"}}),
    (WELL + ";PIP (PSI)\nA;13/01/2025;1\n", "pressure_basis_unknown", {"constants": {"pressure_basis": "gauge"}}),
    (WELL + ";PIP (PSI)\nA;13/01/2025;1\n", "pressure_basis_unknown", {"units": {"PIP (PSI)": "psig"}}),
    (WELL + ";PIP (psig);CHP (psia)\nA;13/01/2025;1;2\n", "pressure_basis_conflict", {"columns": {"CHP (psia)": None}}),
    ("Fecha;RPM\n13/01/2025;1\n", "missing_column", {"constants": {"well": "A"}}),
    (WELL + ";RPM\nA;13/01/2025;1.234\n", "ambiguous_decimal", {"decimal": ","}),
    (WELL + ";RPM\nA;13/01/2025;1,5\nA;14/01/2025;1.5\n", "mixed_decimals", {"decimal": {"RPM": ","}}),
    (WELL + ";RPM\nA;13/01/2025;1,5\n", "decimal_contradicted", None),
    (WELL + "\nA;03/02/2025\n", "ambiguous_date_order", {"dates": "dmy"}),
    (WELL + "\nA;13/02/2025\nA;02/13/2025\n", "mixed_date_order", {"dates": {"Fecha": "mdy"}}),
    (WELL + "\nA;13/02/2025\n", "date_order_contradicted", None),
]


@pytest.mark.parametrize("text, code, fix", DOUBTS, ids=[f"{d[1]}-{i}" for i, d in enumerate(DOUBTS)])
def test_every_doubt_is_refused_and_its_argument_settles_it(tmp_path, text, code, fix):
    raw = raw_csv(tmp_path, text)
    wrong = {}
    if code == "decimal_contradicted":
        wrong, fix = {"decimal": "."}, {}
    if code == "date_order_contradicted":
        wrong, fix = {"dates": "mdy"}, {}
    with pytest.raises(WellkitError, match=code) as refused:
        tables.clean(raw, "tests", **wrong)
    assert refused.value.code == "file_not_settled"
    cleaned = tables.clean(raw, "tests", **fix)
    assert cleaned.counts["rows_read"] == cleaned.counts["accepted"] + cleaned.counts["set_aside"]
    check_replay(tables, raw, "tests", cleaned)


def test_all_doubts_are_named_at_once_and_time_zone_is_required(tmp_path):
    raw = raw_csv(tmp_path, "Fecha;Vel;PIP\n03/02/2025 10:00;1.234;5\n")
    with pytest.raises(WellkitError) as refused:
        tables.clean(raw, "readings")
    for code in ("missing_column", "unit_missing", "time_zone_required", "ambiguous_date_order"):
        assert code in str(refused.value), code


def test_a_stated_basis_that_contradicts_the_header(tmp_path):
    cleaned = run(tmp_path, "Pozo;Fecha;PIP (psig);pressure_basis\nA;13/01/2025;1;\nB;13/01/2025;1;gauge\n"
                  "C;13/01/2025;1;absolute\n")
    assert values(cleaned, "pressure_basis") == ["gauge", "gauge"]
    assert reasons(cleaned) == {4: "pressure_basis:contradicts_header"}


def test_a_monthly_table(tmp_path):
    cleaned = run(tmp_path, "Pozo;Mes;Petróleo (bbl);Días;complete\nA;ene 2025;10;31;si\nA;02/2025;11;28;\n"
                  "A;2025-03-01;12;31;no\nA;15-abr-2025;13;30;\n", "monthly")
    assert values(cleaned, "month") == [date(2025, m, 1) for m in (1, 2, 3, 4)]
    assert cleaned.counts["rules"]["month_start"] == 1


@pytest.mark.parametrize("options, code", [
    ({"columns": {"Netta": None}}, "unknown_header"), ({"units": {"Neta (BPD)": "gallons"}}, "invalid_options"),
    ({"columns": {"Neta (BPD)": "oil"}}, "invalid_options"), ({"constants": {"colour": 1}}, "invalid_options"),
    ({"constants": {"speed_rpm": "fast"}}, "invalid_options"), ({"decimal": ";"}, "invalid_options"),
    ({"dates": "dym"}, "invalid_options"), ({"time_zone": "Caracas"}, "invalid_options"),
    ({"unreadable": "drop"}, "invalid_options"), ({"constants": {"speed_rpm": 1.0}}, "file_not_settled"),
])
def test_a_wrong_option_is_refused_and_never_ignored(tmp_path, options, code):
    with pytest.raises(WellkitError) as refused:
        tables.clean(raw_csv(tmp_path, HEAD + OK), "tests", **options)
    assert refused.value.code == code


def test_files_that_cannot_be_read_as_they_are(tmp_path):
    for name, content, code in [
            ("inch.csv", 'a;b\n1;6" pipe\n2;x"\n', "invalid_file"), ("ragged.csv", "a;b\n1;2;3\n", "invalid_file"),
            ("latin.csv", "a;b\nñ;1\n".encode("latin-1"), "invalid_file"), ("odd.pdf", "x", "invalid_file")]:
        path = tmp_path / name
        path.write_bytes(content if isinstance(content, bytes) else content.encode())
        with pytest.raises((WellkitError, pl.exceptions.PolarsError)) as refused:
            tables.clean(tables.read_raw(path, separator=";"), "tests", constants={"well": "A", "date": "2025-01-01"})
        assert getattr(refused.value, "code", code) == code
    quoted = text_file(tmp_path / "q.csv", 'a;b\n"6"" pipe";"two\nlines"\n')
    assert tables.read_raw(quoted, separator=";").collect().row(0)[2:] == ('6" pipe', "two\nlines")
    two = openpyxl.Workbook()
    two.create_sheet("Other")
    two.save(tmp_path / "two.xlsx")
    with pytest.raises(WellkitError, match="'Sheet', 'Other'"):
        tables.read_raw(tmp_path / "two.xlsx")
    with pytest.raises(WellkitError, match="no file"):
        tables.read_raw(tmp_path / "none.csv")


def test_into_a_new_folder_and_two_runs_give_identical_files(tmp_path):
    raw = tables.read_raw(field_workbook(tmp_path / "field.xlsx"), header_rows=3)
    options = dict(columns={"Bruta (BPD)": "liquid_with_diluent_stb_day"})
    memory = tables.clean(raw, "tests", **options)
    first = tables.clean(raw, "tests", into=tmp_path / "one", **options)
    tables.clean(raw, "tests", into=tmp_path / "two", **options)
    names = sorted(path.name for path in (tmp_path / "one").iterdir())
    assert names == ["changes.parquet", "check.parquet", "rows.parquet", "set_aside.parquet"]
    for name in names:
        assert digest(tmp_path / "one" / name) == digest(tmp_path / "two" / name)
    for part in ("rows", "set_aside", "changes", "check"):
        assert isinstance(getattr(first, part), pl.LazyFrame)
        assert getattr(first, part).collect().equals(getattr(memory, part))
    assert first.counts == memory.counts
    with pytest.raises(WellkitError, match="never replaced"):
        tables.clean(raw, "tests", into=tmp_path / "one", **options)
    with pytest.raises(WellkitError):
        tables.clean(raw, "tests", into=tmp_path / "three")  # refused: nothing is left behind
    assert not list(tmp_path.glob("three*"))


def test_typed_tables_from_parquet_and_pandas(tmp_path):
    data = {"well": ["A", "B"], "date": [date(2025, 1, 13), date(2025, 1, 14)], "speed_rpm": [100.5, float("nan")],
            "valid": [True, False], "note": [1, 2]}
    frame = pl.DataFrame(data)
    cleaned = tables.clean(frame, "tests")
    assert values(cleaned, "speed_rpm") == [100.5, None] and values(cleaned, "date") == data["date"]
    assert values(cleaned, "valid") == [True, False] and values(cleaned, "source_row") == [1, 2]
    frame.write_parquet(tmp_path / "t.parquet")
    again = tables.clean(tables.read_raw(tmp_path / "t.parquet"), "tests")
    assert again.rows.drop("source").equals(cleaned.rows.drop("source"))
    pandas = pytest.importorskip("pandas")
    pytest.importorskip("pyarrow")
    from_pandas = tables.clean(pandas.DataFrame(data), "tests")
    assert from_pandas.rows.equals(cleaned.rows)


def test_match_columns_reads_no_value(tmp_path):
    found = tables.match_columns(raw_csv(tmp_path, "Pozo;PIP (psig);Color\nA;x;y\n"), "tests")
    assert found.columns == ["header", "column", "unit", "status", "candidates", "reason"]
    assert found["status"].to_list() == ["ok", "ok", "not_used"]
    with pytest.raises(WellkitError) as refused:
        tables.match_columns(raw_csv(tmp_path, "Pozo\nA\n"), "faults")
    assert refused.value.code == "unknown_table"


def test_imports_need_no_optional_package_and_a_call_says_how_to_install_it():
    code = ("import sys\nsys.modules['polars'] = None\nsys.modules['python_calamine'] = None\n"
            "import wellkit\nfrom wellkit import WellkitError, tables\n"
            "try:\n    tables.read_raw('x.csv')\nexcept WellkitError as e:\n    print(e.code, e)\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout
    assert out.startswith("optional_backend_missing") and 'pip install "polars>=2,<3"' in out
    assert tables.__all__


def test_a_header_that_reads_as_a_pattern_is_one_column(tmp_path):
    names = ["*", "^w.*$", 'a"b', "'q'"]
    header = ",".join('"' + name.replace('"', '""') + '"' for name in names)
    raw = tables.read_raw(text_file(tmp_path / "p.csv", f"well,date,BNPD,{header}\nB,,1,q,r,s,t\n"))
    out = tables.clean(raw, "tests")
    assert [out.set_aside.to_dicts()[0][name] for name in names] == ["q", "r", "s", "t"]
    typed = pl.DataFrame({"well": ["B"], "date": [date(2025, 1, 1)], "BNPD": [1.0], "^w.*$": [2], "*": [3]})
    assert tables.clean(typed, "tests").counts["accepted"] == 1


def test_a_joined_column_named_as_a_pattern_is_that_column():
    rows = pl.DataFrame({"well": ["A"], "date": [date(2025, 1, 1)], "*": [None], "^w.*$": ["kept"]},
                        schema_overrides={"*": pl.Float64})
    readings = pl.DataFrame({"well": ["A"], "date": [date(2025, 1, 1)], "*": [5.0]})
    joined = tables.join_nearest(rows, readings, "*", within=timedelta(days=1))
    assert joined.row(0, named=True)["*"] == 5.0 and joined.row(0, named=True)["^w.*$"] == "kept"
    steps = tables.regular_steps(joined, every="1d")
    assert steps.columns == [*joined.columns, "gap"]


def test_into_on_a_link_to_nowhere_is_refused_before_the_work(tmp_path):
    os.symlink(tmp_path / "no" / "where", tmp_path / "out")
    raw = tables.read_raw(text_file(tmp_path / "p.csv", "well,date,BNPD\nA,2025-01-01,1\n"))
    with pytest.raises(WellkitError) as error:
        tables.clean(raw, "tests", into=tmp_path / "out")
    assert error.value.code == "output_exists"


def test_a_neutral_group_title_is_read_and_one_that_may_change_the_meaning_is_asked():
    matched = tables.match_columns(pl.DataFrame({"PRODUCCION / BNPD": ["1"], "ACUMULADO / Agua": ["1"]}), "tests")
    assert matched["status"].to_list() == ["ok", "ambiguous"]


def test_a_refusal_carries_what_settles_each_doubt():
    raw = pl.DataFrame({"well": ["A"], "date": ["03/02/2025"], "BNPD": ["1.234"]})
    with pytest.raises(WellkitError) as error:
        tables.clean(raw, "tests")
    asks = {(option, key): answers for doubt in error.value.context["doubts"] for option, key, answers in doubt.asks}
    assert asks == {("dates", "date"): ["dmy", "mdy"], ("decimal", "BNPD"): [",", "."]}


def _book_of(tmp_path, rows):
    path = tmp_path / "b.xlsx"
    book = openpyxl.Workbook()
    for row in rows:
        book.active.append(row)
    book.save(path)
    return tables.read_raw(path)


_HEAD = ["Pozo", "Fecha", "BNPD"]
_OWN = [_HEAD, ["ZZ-1", "2025-01-15", 50], ["ZZ-2", "2025-01-16", 60]]
_LOWER = ["Q-8", "2025-01-17", 875]


def _places(cleaned):
    return [(row["source_row"], row["kind"], row["accepted_after"]) for row in cleaned.check.to_dicts()]


@pytest.mark.parametrize("between", [
    [["TAG-02", "CAL-01", "V-901"]],
    [["Equipo", "Vigencia", 2025]],
    [["Equipo", datetime(2025, 2, 1)]],
    [["Unidad", "S/D", "Factor [9]"]],
    [["Otro equipo", "Vigencia"]],
    [_HEAD],
    [["ZZ-3", "s/d", "s/d"]],
    [["ZZ-3", None, None]],
    [["ZZ-3", None, "parado"]],
])
def test_a_row_that_cannot_be_read_is_listed_when_accepted_rows_follow(tmp_path, between):
    cleaned = tables.clean(_book_of(tmp_path, [*_OWN, *between, _LOWER]), "tests")
    assert cleaned.rows["well"].to_list() == ["ZZ-1", "ZZ-2", "Q-8"]
    assert _places(cleaned) == [(4, "unread", 1)]
    assert cleaned.counts["check"]["total"] == 1
    assert "CHECK row 4 could not be read" in str(cleaned) and "same table" in str(cleaned)


def test_a_final_total_a_repeat_and_lines_below_the_last_row_are_not_listed(tmp_path):
    rows = [*_OWN, _OWN[1], _LOWER, ["TOTAL", None, 985], [], ["Firma del supervisor"]]
    cleaned = tables.clean(_book_of(tmp_path, rows), "tests")
    assert cleaned.counts["accepted"] == 3 and _places(cleaned) == [] and "check" not in cleaned.counts


@pytest.mark.parametrize("heading", [
    ["Equipo", "Vigencia", "Total (kWh)"],
    ["Totalizador", "Vigencia", "Total (kWh)"],
    ["Equipo", "Vigencia", "Gran total (kWh)"],
    ["TOTAL", None, 110],
])
def test_a_total_with_accepted_rows_after_it_is_listed_and_stays_out(tmp_path, heading):
    cleaned = tables.clean(_book_of(tmp_path, [*_OWN, heading, _LOWER]), "tests")
    assert cleaned.rows["well"].to_list() == ["ZZ-1", "ZZ-2", "Q-8"]
    assert [(row, after) for row, _, after in _places(cleaned)] == [(4, 1)]
    assert "CHECK" in str(cleaned) and "row 4 (" in str(cleaned) or "CHECK row 4 " in str(cleaned)


def test_subtotals_are_one_line_and_do_not_bury_the_rest(tmp_path):
    rows = [_HEAD]
    for number in range(1, 6):
        rows += [["ZZ-1", f"2025-01-{number:02d}", number], ["TOTAL", None, number]]
    rows += [["nota"], ["Gran total (kWh)", "Vigencia"], _LOWER, ["TOTAL", None, 890]]
    cleaned = tables.clean(_book_of(tmp_path, rows), "tests")
    check = cleaned.counts["check"]
    assert check["total"] == 1 and check["total_rows"] == 6 and cleaned.check.height == 7
    assert check["total_first"][0]["text"] == "Gran total (kWh) | Vigencia"  # not a plain label: first
    lines = [line for line in str(cleaned).splitlines() if "CHECK" in line]
    assert len(lines) == 2 and "row 12 could not be read" in lines[0] and "6 total row(s)" in lines[1]


def test_a_blank_gap_counts_only_rows_accepted_in_the_end(tmp_path):
    cleaned = tables.clean(_book_of(tmp_path, [*_OWN, [], _LOWER, ["ZZ-1", "2025-02-01", 3]]), "tests")
    assert _places(cleaned) == [(5, "blank_gap", 2)] and "follows a blank gap" in str(cleaned)
    repeat = tables.clean(_book_of(tmp_path, [*_OWN, [], _OWN[1]]), "tests")
    assert _places(repeat) == []


def test_many_places_are_grouped_and_all_are_in_the_result(tmp_path):
    rows = [_HEAD]
    for number in range(1, 8):
        rows += [["nota"], ["ZZ-1", f"2025-01-{number:02d}", number]]
    cleaned = tables.clean(_book_of(tmp_path, rows), "tests", into=tmp_path / "out")
    assert cleaned.counts["check"]["total"] == 7 and len(cleaned.counts["check"]["first"]) == 3
    assert cleaned.check.collect().height == 7
    assert str(cleaned).count("CHECK") == 4 and "CHECK 7 rows" in str(cleaned)


def test_stop_row_ends_the_table_and_later_rows_take_part_in_no_check(tmp_path):
    raw = _book_of(tmp_path, [["Pozo", "Mes", "oil_stb"], ["ZZ-1", "2025-01-01", 100], ["TAG-02", "CAL-01", "V-901"],
                              ["ZZ-1", "2025-01-25", 200]])
    cleaned = tables.clean(raw, "monthly", stop_row=3)
    assert cleaned.counts["accepted"] == 1 and cleaned.counts["reasons"] == {"after_stop_row": 2}
    assert cleaned.counts["rules"]["stop_row"] == 2 and _places(cleaned) == []
    for wrong in ("4", 0, True):
        with pytest.raises(WellkitError) as refused:
            tables.clean(raw, "monthly", stop_row=wrong)
        assert refused.value.code == "invalid_options"


def test_a_sheet_with_plain_english_headers_is_understood():
    raw = pl.DataFrame({"Well": ["A"], "Date": ["25/01/2025"], "Oil (BPD)": ["100"], "RPM": ["150"]}).lazy()
    matched = tables.match_columns(raw, "tests")
    assert matched["column"].to_list() == ["well", "date", "oil_rate_stb_day", "speed_rpm"]
    assert set(matched["status"]) == {"ok"}


def test_a_job_or_an_event_needs_only_its_required_columns(tmp_path):
    jobs = run(tmp_path, "Well;Job date\nA;25/01/2025\n", "jobs")
    assert values(jobs, "job_date") == [date(2025, 1, 25)]
    events = run(tmp_path, "Well;Date;Event;End date\nA;25/01/2025;workover;\n", "events")
    assert values(events, "kind") == ["workover"]
