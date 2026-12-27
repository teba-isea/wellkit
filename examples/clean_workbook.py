"""Turn an export with the usual disorder into a standard test table, on invented data."""

from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

from wellkit import tables

# A title row, day/month dates, decimal commas, a placeholder, two values in one cell, a total row
# and a row printed twice.
EXPORT = """REPORTE DE PRUEBAS (invented);;;;;
Pozo;Fecha;Neta (BPD);AyS %;RPM;PIP (psig)
X-05;03/01/2025;120;35,5;180;450
X5;25/01/2025;1.234,5;36;27 ,4;s/d
X-06;13/01/2025;100;30;200/210;400
X-07;07/01/2025;95;30;200;400
TOTAL;;1549,5;;;
X-07;07/01/2025;95;30;200;400
"""

with TemporaryDirectory() as folder:
    path = Path(folder) / "tests.csv"
    path.write_text(EXPORT, encoding="utf-8")

    raw = tables.read_raw(path, header_rows=2, separator=";")
    print(tables.match_columns(raw, "tests"))

    # X5 and X-05 read alike. Accept the proposals that are right and pass them on.
    names = raw.collect()["Pozo"].drop_nulls().to_list()
    proposed = tables.match_wells(names, ["X-05", "X-06", "X-07"])
    aliases = {row["name"]: row["well"] for row in proposed.to_dicts() if row["status"] == "proposed"}

    cleaned = tables.clean(raw, "tests", aliases=aliases)
    print(cleaned)
    print(cleaned.set_aside.select("source_row", "reason", "Pozo", "RPM"))
    print(cleaned.changes.filter(cleaned.changes["source_row"].is_not_null()))
    assert cleaned.counts["rows_read"] == 6 and cleaned.counts["accepted"] == 3

    # Put the nearest speed log beside each test that lacks one, and see where days are missing.
    log = Path(folder) / "speed.csv"
    log.write_text("well;time;rpm\nX-05;2025-01-25 06:00;185\n", encoding="utf-8")
    readings = tables.clean(tables.read_raw(log, separator=";"), "readings", time_zone="America/Caracas")
    without_speed = cleaned.rows.drop("speed_rpm")
    joined = tables.join_nearest(without_speed, readings.rows, "speed_rpm", within=timedelta(days=1))
    print(joined.select("well", "date", "speed_rpm", "speed_rpm_read_at", "speed_rpm_not_joined", "computed"))
    stepped = tables.regular_steps(cleaned.rows.select("well", "date", "oil_rate_stb_day"), every="1d",
                                   through=date(2025, 1, 26))
    print(stepped.filter(stepped["well"] == "X-05").head(3))
