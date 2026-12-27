"""Tables in: the optional Polars backend, pandas or Polars input and the standard column types.

Shared by ``wellkit.tables`` and ``wellkit.field``. Importing this module imports no optional package.
"""

from datetime import time

from ._errors import WellkitError
from ._table_columns import TABLES

INSTALL = 'install it with pip install "polars>=2,<3" "python-calamine>=0.11,<1"'


def refuse(code, message, field=None):
    raise WellkitError(message, code=code, field=field)


def optional(name):
    """Import an optional package, or say how to install it."""
    from importlib import import_module

    try:
        return import_module(name)
    except ModuleNotFoundError as error:
        if (error.name or "").partition(".")[0] != name.partition(".")[0]:
            raise
        refuse("optional_backend_missing", f"this function needs {name}: {INSTALL}", "backend")


def literal(name: str):
    """The column called ``name`` as an expression, also when the name reads as a pattern.

    ``pl.col("*")`` is every column and ``pl.col("^a$")`` a regular expression. A header of a user's
    file may be either, so no such name reaches Polars through ``col`` or as a plain text.
    """
    optional("polars")
    from polars import selectors

    return selectors.by_name(name).as_expr()


def frame(data, name="table"):
    """A Polars or pandas table as a Polars LazyFrame. A named pandas index is refused."""
    pl = optional("polars")
    if isinstance(data, pl.LazyFrame):
        return data
    if isinstance(data, pl.DataFrame):
        return data.lazy()
    if type(data).__module__.partition(".")[0] != "pandas" or not hasattr(data, "columns"):
        refuse("invalid_table", f"{name} must be a Polars or pandas table", name)
    if any(level is not None for level in data.index.names):
        refuse("index_not_a_column", f"{name}: call reset_index() so that the index becomes a column", name)
    try:
        return pl.from_pandas(data).lazy()
    except ImportError:
        refuse("optional_backend_missing", f"{name}: this pandas table needs pyarrow: pip install pyarrow", "backend")
    except (TypeError, ValueError) as error:  # mixed types in a column, or two columns with one name
        refuse("invalid_table", f"{name} cannot be read from pandas: {str(error).splitlines()[0]}", name)


def typed(data, table):
    """``data`` as a DataFrame with the column types of standard ``table``.

    NaN is blank and a midnight timestamp is a date. A required column that is absent, or a column
    of another type, is refused. Columns that the standard table does not name are left as they are.
    """
    lf = frame(data, table)
    pl = optional("polars")
    out = lf.collect()
    absent = [c.name for c in TABLES[table] if c.required and c.name not in out.columns]
    if absent:
        refuse("missing_columns", f"{table}: the table has no column {', '.join(absent)}", table)
    cast = []
    for column in TABLES[table]:
        if column.name not in out.columns:
            continue
        values, kind = out[column.name], column.type
        have = values.dtype
        value = pl.col(column.name)
        want = {"text": pl.String, "number": pl.Float64, "yes_no": pl.Boolean, "date": pl.Date,
                "month": pl.Date, "time": pl.Datetime("us", "UTC")}[kind]
        if values.null_count() == len(values) or (have.is_float() and values.is_nan().sum() + values.null_count() == len(values)):
            cast.append(pl.lit(None, want).alias(column.name))
            continue
        if kind == "number" and have.is_numeric():
            cast.append(value.cast(pl.Float64).fill_nan(None))
        elif kind == "text" and (have in (pl.String, pl.Categorical, pl.Enum) or have.is_integer()):
            cast.append(value.cast(pl.String))
        elif kind == "yes_no" and have == pl.Boolean:
            continue
        elif kind in ("date", "month") and (have == pl.Date or isinstance(have, pl.Datetime)):
            if have != pl.Date and (values.dt.time().drop_nulls() != time()).any():
                refuse("column_type", f"{table}.{column.name} holds times of day; give dates", column.name)
            if kind == "month" and (values.dt.day().drop_nulls() != 1).any():
                refuse("column_type", f"{table}.{column.name} must hold the first day of each month", column.name)
            # The calendar date where the timestamp was taken: casting a zoned one gives the UTC date.
            local = value.dt.replace_time_zone(None) if getattr(have, "time_zone", None) else value
            cast.append(local.cast(pl.Date))
        elif kind == "time" and isinstance(have, pl.Datetime) and have.time_zone:
            cast.append(value.dt.convert_time_zone("UTC").cast(want))
        else:
            expected = {"time": "timestamps with a time zone", "yes_no": "True or False",
                        "number": "numbers", "text": "text"}.get(kind, "dates")
            refuse("column_type", f"{table}.{column.name} must hold {expected}, not {have}", column.name)
    return out.with_columns(cast)
