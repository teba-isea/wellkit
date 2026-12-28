"""Write examples/field.xlsx, the invented workbook of the guides and of both READMEs.

Run ``python docs/make_field_workbook.py`` after changing it. Needs openpyxl.
``tests/test_field_workbook.py`` fails when the file is out of date.

The sheets ``Tests`` and ``Pruebas`` hold the same rows, with headers in English and in Spanish.
What was planted, so that the guides have something to find:

- X-01, X-02 and X-03 lose pump efficiency from July 2024.
- X-05: its last test was typed in m3/d under a header in barrels.
- X-07 stopped at the end of November 2024.
- X-10 got a larger pump speed on 20 August 2024 (sheet ``Jobs``).
- X-12 was closed 6 days in each of the last three months (sheet ``Months``).
- In the test sheets: a title, a total, a row printed twice, a row with two speeds in one cell,
  a pressure not read and some dates typed as text.
"""

import calendar
from datetime import date, datetime, timedelta
from pathlib import Path
from random import Random

FILE = Path(__file__).resolve().parents[1] / "examples" / "field.xlsx"
WELLS = [f"X-{n:02d}" for n in range(1, 13)]
JOB = date(2024, 8, 20)
HEADERS = {
    "Tests": ("WELL TESTS (invented)", ("Well", "Date", "RPM", "Gross (BPD)", "Water cut %", "Diluent (BPD)",
                                        "PIP (psig)", "Displacement (bbl/d/rpm)", "Remarks")),
    "Pruebas": ("PRUEBAS DE POZO (inventadas)", ("Pozo", "Fecha", "RPM", "Bruta (BPD)", "AyS %", "Diluente (BPD)",
                                                 "PIP (psig)", "Desplazamiento (bbl/d/rpm)", "Observaciones")),
}


def _speed(i, day):
    return 150 + 5 * (i % 3) + (30 if WELLS[i] == "X-10" and day > JOB else 0)


def _wear(i, day):
    """Share of the pump efficiency left."""
    months = max(0.0, (day - date(2024, 7, 1)).days / 30.4)
    return 1 - 0.035 * months * (i < 3)


def _oil(i, day):
    """Net oil of a producing day, stb/d, before the scatter of a test or a month."""
    months = (day - date(2021, 1, 1)).days / 30.4
    start = 0.72 + 0.03 * (i % 4)          # share of the pump filled by oil in January 2021
    return 5.0 * _speed(i, day) * start * 0.996**months * _wear(i, day)


def test_rows():
    """(rows of the test sheets below the header); remarks in English."""
    random, rows = Random(11), []
    for i, well in enumerate(WELLS):
        for k in range(14):
            day = date(2023, 12, 3) + timedelta(days=30 * k + i)
            cut = 0.10 + 0.01 * (i % 5) + 0.001 * k
            diluent = 100 + i
            liquid = (_oil(i, day) * random.gauss(1, 0.015) + diluent) / (1 - cut)
            speed, intake, remark = _speed(i, day), 330 + 8 * i - 2 * k, None
            if well == "X-05" and k == 13:
                liquid /= 6.2898
            if well == "X-07" and day > date(2024, 11, 30):
                rows.append([well, day, 0, 0, None, 0, None, 5.0, "stopped"])
                continue
            if (i, k) == (8, 4):
                intake = "n/a"
            if (i, k) == (5, 6):
                speed = "155/160"
            written = f"{day:%d/%m/%Y}" if (i + k) % 9 == 0 else day
            rows.append([well, written, speed, round(liquid, 1), round(100 * cut, 1), diluent, intake, 5.0, remark])
    rows.insert(30, list(rows[29]))
    rows.append(["TOTAL", None, None, round(sum(r[3] for r in rows), 1), None, None, None, None, None])
    return rows


def month_rows():
    """Well, month, oil in barrels and days on, from January 2017 to December 2024."""
    random, rows = Random(5), []
    for i, well in enumerate(WELLS):
        drift = 0.0
        for k in range(96):
            first = date(2017 + k // 12, k % 12 + 1, 1)
            days = on = calendar.monthrange(first.year, first.month)[1]
            if well == "X-12" and first >= date(2024, 10, 1):
                on -= 6
            if well == "X-07" and first == date(2024, 12, 1):
                on = 0
            drift = 0.6 * drift + random.gauss(0, 0.03)
            rows.append([well, first, round(_oil(i, first + timedelta(days=days // 2)) * (1 + drift) * on), on])
    return rows


def sheets():
    """{sheet: its rows, titles and headers included}."""
    made = {name: [[title], [], list(header), *test_rows()] for name, (title, header) in HEADERS.items()}
    made["Months"] = [["Well", "Month", "Oil (bbl)", "Days on"], *month_rows()]
    made["Jobs"] = [["Well", "Job date"], ["X-10", JOB]]
    return made


def write(path=FILE):
    from openpyxl import Workbook

    book = Workbook()
    book.remove(book.active)
    book.properties.creator = "wellkit"
    book.properties.created = book.properties.modified = datetime(2025, 1, 10)
    for name, rows in sheets().items():
        page = book.create_sheet(name)
        for row in rows:
            page.append(row)
        for column in "ABCDEFGHI":
            page.column_dimensions[column].width = 14
    book.save(path)


if __name__ == "__main__":
    write()
