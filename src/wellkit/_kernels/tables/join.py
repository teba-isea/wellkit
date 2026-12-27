"""Readings beside the rows that ask for them, and regular time steps. Gaps and ties are marked."""

from datetime import date, datetime, timedelta

from ..._frames import frame, optional, refuse, literal

PRESSURE = "_psi"


def _instant_column(table, name):
    for key in ("time", "date", "month"):
        if key in table.columns:
            return key
    refuse("missing_columns", f"{name}: the table needs a time, date or month column", name)


def _check_instants(table, key, name):
    pl = optional("polars")
    kind = table.schema[key]
    good = isinstance(kind, pl.Datetime) and kind.time_zone if key == "time" else kind == pl.Date
    if not good:
        refuse("column_type", f"{name}.{key} must hold " + ("timestamps with a time zone" if key == "time" else "dates"), key)
    if "well" not in table.columns:
        refuse("missing_columns", f"{name} needs a well column", name)
    if table["well"].null_count() or table[key].null_count():
        refuse("missing_value", f"{name}: every row needs a well and a {key}", name)


def _with_computed(table, mask, name):
    """Add ``name`` to the ``computed`` list of the rows in ``mask``."""
    pl = optional("polars")
    old = pl.col("computed")
    return table.with_columns(
        computed=pl.when(mask).then(pl.when(old.is_null() | (old == "")).then(pl.lit(name))
                                    .otherwise(old + "; " + name)).otherwise(old))


def join_nearest(rows, readings, columns, within, direction):
    pl = optional("polars")
    table, found = frame(rows, "rows").collect(), frame(readings, "readings").collect()
    if type(within) is not timedelta or within < timedelta(0):
        refuse("invalid_options", "within must be a timedelta, zero or longer", "within")
    if direction not in ("nearest", "backward", "forward"):
        refuse("invalid_options", "direction must be 'nearest', 'backward' or 'forward'", "direction")
    columns = [columns] if type(columns) is str else list(columns)
    if not columns or len(set(columns)) != len(columns) or set(columns) & {"well", "time", "date", "month", "computed",
                                                                             "pressure_basis"}:
        refuse("invalid_options", "columns must name value columns of readings, each once", "columns")
    absent = [c for c in columns if c not in found.columns]
    if absent:
        refuse("missing_columns", f"readings has no column {', '.join(absent)}", "columns")
    key = _instant_column(table, "rows")
    if key == "month":
        refuse("invalid_table", "rows: a month is not an instant; join monthly tables with Polars", "rows")
    _check_instants(table, key, "rows")
    _check_instants(found, "time" if "time" in found.columns else "date", "readings")
    reading_key = "time" if "time" in found.columns else "date"
    added = [f"{c}{suffix}" for c in columns for suffix in ("_read_at", "_not_joined")]
    if set(added) & set(table.columns):
        refuse("column_exists", f"rows already has {sorted(set(added) & set(table.columns))}", "rows")

    # A date is compared as 12:00 UTC of that day, the middle of it.
    def instant(column):
        value = literal(column)
        if column == "time":
            return value.dt.convert_time_zone("UTC").cast(pl.Datetime("us", "UTC"))
        return (value.cast(pl.Datetime("us")) + pl.duration(hours=12)).dt.replace_time_zone("UTC")

    if "computed" not in table.columns:
        table = table.with_columns(computed=pl.lit(None, pl.String))
    table = table.with_row_index("__row").with_columns(__at=instant(key)).sort("__at", maintain_order=True)
    found = found.with_columns(__at=instant(reading_key))
    basis_read = "pressure_basis" in found.columns
    for column in columns:
        pressure = column.endswith(PRESSURE)
        if column in table.columns:
            have, got = table.schema[column], found.schema[column]
            if have != got and have != pl.Null and not (have.is_numeric() and got.is_numeric()):
                refuse("column_type", f"{column} is {have} in rows and {got} in readings", column)
        else:
            table = table.with_columns(pl.lit(None, found.schema[column]).alias(column))
        values = [literal(column)] + ([pl.col("pressure_basis")] if pressure and basis_read else [])
        kept = found.filter(literal(column).is_not_null() & (
            literal(column).is_not_nan() if found.schema[column].is_float() else pl.lit(True)))
        kinds = pl.struct(values).n_unique()
        by_time = (kept.group_by("well", "__at").agg(*[e.first() for e in values], kinds.alias("__kinds"))
                   .sort("__at").rename({column: "__value"} | ({"pressure_basis": "__basis"} if len(values) > 1 else {})))
        sides = []
        for side in ("backward", "forward"):
            if direction not in ("nearest", side):
                continue
            joined = table.select("__row", "well", "__at").join_asof(
                by_time.with_columns(__read=pl.col("__at")), on="__at", by="well", strategy=side, tolerance=within,
                check_sortedness=False)
            sides.append(joined.drop("well").with_columns(__distance=(pl.col("__read") - pl.col("__at")).abs()).drop("__at"))
        best = sides[0]
        value_names = [n for n in best.columns if n not in ("__row",)]
        if len(sides) == 2:
            other = sides[1].rename({n: n + "2" for n in value_names})
            best = best.join(other, on="__row", how="left", maintain_order="left")
            later = pl.col("__distance").is_null() | (pl.col("__distance2") < pl.col("__distance")).fill_null(False)
            differs = pl.col("__value") != pl.col("__value2")
            if "__basis" in value_names:
                differs = differs | pl.col("__basis").ne_missing(pl.col("__basis2"))
            tie = (pl.col("__distance") == pl.col("__distance2")) & differs
            best = best.with_columns(__tie=tie.fill_null(False)).with_columns(
                [pl.when(later).then(pl.col(n + "2")).otherwise(pl.col(n)).alias(n) for n in value_names])
        else:
            best = best.with_columns(__tie=pl.lit(False))
        best = best.with_columns(__tie=pl.col("__tie") | (pl.col("__kinds") > 1).fill_null(False))
        if "__basis" not in best.columns:
            best = best.with_columns(__basis=pl.lit(None, pl.String))
        table = table.join(best.select("__row", "__value", "__read", "__tie", "__basis"), on="__row", how="left",
                           maintain_order="left")
        blank = literal(column).is_null() | (literal(column).is_nan() if table.schema[column].is_float() else pl.lit(False))
        why = (pl.when(pl.col("__value").is_null()).then(pl.lit("none_within"))
               .when(pl.col("__tie")).then(pl.lit("equally_near_differ")))
        fill_basis = pl.lit(False)
        if pressure:
            stated = pl.col("pressure_basis") if "pressure_basis" in table.columns else pl.lit(None, pl.String)
            others = [n for n in table.columns if n.endswith(PRESSURE) and n != column]
            has_other = pl.any_horizontal([pl.col(n).is_not_null() for n in others]) if others else pl.lit(False)
            # One row has one basis: never put a gauge reading beside an absolute or unstated pressure.
            why = (why.when(stated.is_not_null() & pl.col("__basis").is_null()).then(pl.lit("pressure_basis_unknown"))
                   .when((stated != pl.col("__basis")).fill_null(False)).then(pl.lit("pressure_basis_differs"))
                   .when(stated.is_null() & pl.col("__basis").is_not_null() & has_other)
                   .then(pl.lit("pressure_basis_unknown")))
            fill_basis = stated.is_null() & pl.col("__basis").is_not_null()
        table = table.with_columns(__why=pl.when(blank).then(why))
        take = blank & pl.col("__why").is_null() & pl.col("__value").is_not_null()
        table = table.with_columns(__take=take, __fill=take & fill_basis)
        if pressure and basis_read:
            if "pressure_basis" not in table.columns:
                table = table.with_columns(pressure_basis=pl.lit(None, pl.String))
            table = _with_computed(table, pl.col("__fill"), "pressure_basis")
            table = table.with_columns(
                pressure_basis=pl.when(pl.col("__fill")).then(pl.col("__basis")).otherwise(pl.col("pressure_basis")))
        table = _with_computed(table, pl.col("__take"), column)
        kind = pl.Float64 if table.schema[column].is_numeric() or table.schema[column] == pl.Null else table.schema[column]
        table = table.with_columns(
            pl.when(pl.col("__take")).then(pl.col("__value").cast(kind)).otherwise(literal(column).cast(kind)).alias(column),
            pl.when(pl.col("__take")).then(pl.col("__read")).alias(f"{column}_read_at"),
            pl.col("__why").alias(f"{column}_not_joined"),
        ).drop("__value", "__read", "__tie", "__basis", "__why", "__take", "__fill")
    return table.sort("__row").drop("__row", "__at")


def regular_steps(rows, every, through):
    pl = optional("polars")
    table = frame(rows, "rows").collect()
    key = _instant_column(table, "rows")
    _check_instants(table, key, "rows")
    if type(every) is timedelta:
        every = f"{every // timedelta(microseconds=1)}us"
    if type(every) is not str:
        refuse("invalid_options", "every must be a timedelta or a text such as '1d', '1mo' or '1h'", "every")
    if "gap" in table.columns:
        refuse("column_exists", "rows already has a gap column", "rows")
    if through is not None:
        right = (isinstance(through, datetime) and through.tzinfo is not None) if key == "time" else type(through) is date
        if not right:
            refuse("invalid_options", "through must be " + ("a datetime with a time zone" if key == "time" else "a date"),
                   "through")
    if table.select("well", key).is_duplicated().any():
        refuse("conflicting_rows", f"two rows share one well and {key}", "rows")
    kind = table.schema[key]
    ends = table.group_by("well", maintain_order=True).agg(__low=pl.col(key).min(), __high=pl.col(key).max())
    if through is not None:
        ends = ends.with_columns(__high=pl.max_horizontal("__high", pl.lit(through).cast(kind)))
    between = pl.datetime_ranges if key == "time" else pl.date_ranges
    try:
        grid = ends.select("well", between("__low", "__high", interval=every).alias(key)).explode(key)
    except (pl.exceptions.PolarsError, ValueError) as error:
        refuse("invalid_options", f"every={every!r}: {str(error).splitlines()[0]}", "every")
    off = table.join(grid, on=["well", key], how="anti")
    if off.height:
        first = off.row(0, named=True)
        refuse("off_grid", f"{off.height} row(s) are not on the {every!r} grid that starts at each well's first row, "
               f"first: well {first['well']!r} at {first[key]}", "rows")
    out = grid.join(table.with_columns(__there=pl.lit(True)), on=["well", key], how="left", maintain_order="left")
    out = out.with_columns(gap=pl.col("__there").is_null())
    return out.select(*[literal(name) for name in table.columns], "gap")
