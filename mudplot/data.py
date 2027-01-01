"""Data ingestion: turn many input formats into ``dict[str, list]`` columns.

Dependency-free by design (part of the declarative core): everything is done with
duck typing and the standard library, so importing this never pulls numpy,
pandas, polars, etc. Supported inputs:

* ``None``                         -> ``{}``
* mapping / dict of columns        -> ``{name: [values...]}``
* list/tuple of dict records       -> pivoted to columns
* list/tuple of rows (2-D)         -> columns ``c0, c1, ...``
* pandas / polars DataFrame        -> via ``.columns`` + column access
* numpy structured array           -> via ``dtype.names``
* numpy / array 2-D                 -> columns ``c0, c1, ...``
* pyarrow Table (``.to_pydict``)   -> its dict
* any object with ``.to_dict()``   -> its dict
* DB-API connection + ``query=``/``params=`` -> parameterized result set
* executed DB-API cursor           -> via ``.description`` + rows
"""

from __future__ import annotations

import math
import sys
from collections.abc import Mapping
from dataclasses import fields, is_dataclass, replace
from datetime import date, time
from inspect import getattr_static
from typing import Any

__all__ = ["to_columns"]


def _plain_value(value):
    """Normalize common table scalars to dependency-free JSON values."""
    if value is None or type(value) in (bool, int, str):
        return value
    if isinstance(value, float):
        return None if math.isnan(value) else float(value)  # also of np.float64
    value_type = type(value)
    if value_type.__name__ in (
        "NAType",
        "NaTType",
    ) and value_type.__module__.startswith("pandas"):
        return None
    if value_type.__name__ in ("MaskedArray", "MaskedConstant"):
        # ndarray.item() returns the stored value even when the scalar is masked.
        ma = sys.modules.get("numpy.ma")
        if (
            ma is not None
            and isinstance(value, ma.MaskedArray)
            and value.ndim == 0
            and ma.is_masked(value)
        ):
            return None
    if value_type.__module__.startswith("numpy") and getattr(value, "ndim", None) == 0:
        kind = getattr(getattr(value, "dtype", None), "kind", None)
        if kind == "M" and value_type.__name__ != "datetime64":
            # item() on a zero-dimensional datetime array is an epoch integer
            # below microsecond units; its scalar keeps the exact ISO text.
            value = value[()]
            value_type = type(value)
        if kind in ("f", "M", "m") and bool(value != value):
            return None
    if isinstance(value, (date, time)):
        return value.isoformat()
    item = getattr(value, "item", None)
    if callable(item):
        try:
            converted = item()
        except (TypeError, ValueError, OverflowError):
            pass
        else:
            if (
                value_type.__name__ == "datetime64"
                and value_type.__module__.startswith("numpy")
                and type(converted) is int
            ):
                return str(value)
            if converted is not value and (
                type(converted)
                in (bool, int, float, str, bytes, list, tuple, dict, type(None))
                or isinstance(converted, (date, time))
            ):
                return _plain_value(converted)
    return value


def _to_list(v) -> list:
    """Coerce a column-ish value to a plain JSON-compatible list."""
    if isinstance(v, (list, tuple)):
        out = list(v)
    elif (
        type(v).__module__.startswith("polars")
        and type(getattr(v, "dtype", None)).__name__ == "Datetime"
        and v.dtype.time_unit == "ns"
    ):
        zone = v.dtype.time_zone
        fmt = "%Y-%m-%dT%H:%M:%S%.9f" + ("%:z" if zone else "")
        text = v.dt.to_string(fmt)
        restored = text.str.to_datetime(format=fmt, time_unit="ns", time_zone=zone)
        if not restored.equals(v):
            raise ValueError(
                "nanosecond datetime formatting is not lossless for this timezone"
            )
        out = text.to_list()
    elif getattr(getattr(v, "dtype", None), "kind", None) == "M":
        if getattr(v, "ndim", 0) > 1:
            raise ValueError(
                "datetime columns must be scalar or 1-D; pass 2-D arrays as row data"
            )
        out = list(v) if getattr(v, "ndim", 0) else [v[()]]
    elif hasattr(v, "tolist"):  # numpy array / pandas Series / polars Series
        out = v.tolist()
        if isinstance(out, tuple):
            out = list(out)
        elif not isinstance(out, list):
            out = [out]
    elif isinstance(v, (str, bytes)):
        out = [v]
    else:
        try:
            out = list(v)
        except TypeError:
            out = [v]
    return [_plain_value(value) for value in out]


def plain_arguments(value):
    """Replace NumPy scalars and arrays in builder arguments by plain values.

    Tables are normalised on ingestion. Limits, sizes, orders and the other
    arguments are stored as given, so ``xlim(df.x.min(), df.x.max())`` needs the
    same treatment before it can be saved. Unchanged values keep their identity.
    """
    if value is None or type(value) in (bool, int, float, str):
        return value
    if type(value).__module__.partition(".")[0] == "numpy":
        if getattr(value, "ndim", 0) > 1:
            return value.tolist()
        return _to_list(value) if getattr(value, "ndim", 0) else _plain_value(value)
    if is_dataclass(value) and not isinstance(value, type):
        changes = {}
        for item in fields(value):
            old = getattr(value, item.name)
            new = plain_arguments(old)
            if new is not old:
                changes[item.name] = new
        return replace(value, **changes) if changes else value
    if isinstance(value, (list, tuple)):
        new = [plain_arguments(item) for item in value]
        if all(a is b for a, b in zip(new, value, strict=True)):
            return value
        return tuple(new) if isinstance(value, tuple) else new
    if isinstance(value, dict):
        new = {key: plain_arguments(item) for key, item in value.items()}
        return new if any(new[key] is not value[key] for key in value) else value
    return value


def _column_names(names, source: str) -> list[str]:
    normalized: list[str] = []
    seen: set[str] = set()
    for raw_name in names:
        name = str(raw_name)
        if name in seen:
            raise ValueError(
                f"{source} column names must be unique after string conversion; "
                f"duplicate {name!r}"
            )
        seen.add(name)
        normalized.append(name)
    return normalized


def _mapping_to_columns(data: Mapping, source: str) -> dict[str, list]:
    items = list(data.items())
    names = _column_names((key for key, _value in items), source)
    return {
        name: _to_list(value) for name, (_key, value) in zip(names, items, strict=True)
    }


def _is_structured_ndarray(data: Any) -> bool:
    # A DataFrame may expose a column (and even a Series index label) through
    # dynamic attribute lookup; an ndarray's dtype is an actual attribute.
    if getattr_static(data, "dtype", None) is None:
        return False
    dtype = getattr(data, "dtype", None)
    return dtype is not None and getattr(dtype, "names", None) is not None


def _is_ndarray_2d(data: Any) -> bool:
    return getattr(data, "ndim", None) == 2 and hasattr(data, "tolist")


def _is_dbapi_cursor(data: Any) -> bool:
    # executed DB-API cursor: has ``description`` and is iterable / fetchable
    return hasattr(data, "description") and (
        hasattr(data, "fetchall") or hasattr(data, "__iter__")
    )


def _records_to_columns(records: list[Mapping]) -> dict[str, list]:
    normalized = []
    for index, record in enumerate(records):
        if not isinstance(record, Mapping):
            raise TypeError(f"record {index} must be a mapping")
        items = list(record.items())
        names = _column_names((key for key, _value in items), f"record {index}")
        normalized.append(
            {
                name: _plain_value(value)
                for name, (_key, value) in zip(names, items, strict=True)
            }
        )
    # union of keys, preserving first-seen order
    keys: list[str] = []
    for record in normalized:
        for key in record:
            if key not in keys:
                keys.append(key)
    return {key: [record.get(key) for record in normalized] for key in keys}


def _row_values(row, where: str) -> list:
    message = f"{where} must be a sequence of values, not {type(row).__name__}"
    if isinstance(row, (str, bytes, Mapping)):
        raise TypeError(message)
    try:
        return list(row)
    except TypeError as error:
        raise TypeError(message) from error


def _rows_to_columns(rows) -> dict[str, list]:
    # rows: iterable of equal-length sequences -> c0, c1, ...
    as_lists = [_row_values(row, f"row {index}") for index, row in enumerate(rows)]
    if not as_lists:
        return {}
    ncols = len(as_lists[0])
    for index, row in enumerate(as_lists):
        if len(row) != ncols:
            raise ValueError(f"row {index} has {len(row)} values; expected {ncols}")
    return {f"c{j}": [_plain_value(row[j]) for row in as_lists] for j in range(ncols)}


def _cursor_to_columns(cur) -> dict[str, list]:
    names = _column_names((d[0] for d in cur.description), "DB result")
    rows = cur.fetchall() if hasattr(cur, "fetchall") else list(cur)
    cols: dict[str, list] = {name: [] for name in names}
    for index, row in enumerate(rows):
        values = _row_values(row, f"DB result row {index}")
        if len(values) != len(names):
            raise ValueError(
                f"DB result row {index} has {len(values)} values; expected {len(names)}"
            )
        for name, val in zip(names, values, strict=True):
            cols[name].append(_plain_value(val))
    return cols


def to_columns(
    data: Any, *, query: str | None = None, params: Any = ()
) -> dict[str, list]:
    """Convert ``data`` into an ordered ``dict`` of ``{column: [values]}``.

    If ``query`` is given, ``data`` is treated as a DB-API connection and the
    statement is executed with DB-API ``params`` to produce the result set.
    """
    if query is not None:
        cur = data.cursor()
        try:
            # The local caller supplies the statement; dynamic values stay in params.
            # pi-lens-ignore: python-sql-injection
            cur.execute(query, params)
            return _cursor_to_columns(cur)
        finally:
            close = getattr(cur, "close", None)
            if callable(close):
                close()

    if data is None:
        return {}

    if isinstance(data, Mapping):
        return _mapping_to_columns(data, "mapping")

    to_pydict = getattr(data, "to_pydict", None)
    if callable(to_pydict):  # Arrow tables expose arrays, not names, in .columns
        if hasattr(data, "column_names"):
            _column_names(data.column_names, "PyArrow table")
        columns = to_pydict()
        if not isinstance(columns, Mapping):
            raise TypeError("to_pydict() must return a mapping")
        return _mapping_to_columns(columns, "PyArrow table")

    if _is_structured_ndarray(data):
        raw_names = list(data.dtype.names)
        names = _column_names(raw_names, "structured array")
        return {
            name: _to_list(data[raw_name])
            for name, raw_name in zip(names, raw_names, strict=True)
        }

    # DataFrame attribute lookup can return a user column named description;
    # the named-column protocol takes precedence over cursor/row fallbacks.
    if hasattr(data, "columns") and hasattr(data, "__getitem__"):
        raw_names = list(data.columns)
        names = _column_names(raw_names, "DataFrame")
        return {
            name: _to_list(data[raw_name])
            for name, raw_name in zip(names, raw_names, strict=True)
        }

    if _is_dbapi_cursor(data):
        return _cursor_to_columns(data)

    if isinstance(data, (list, tuple)):
        if len(data) == 0:
            return {}
        first = data[0]
        if isinstance(first, Mapping):
            return _records_to_columns(list(data))
        # NOTE: strings/bytes have __len__ too but are scalars here, not row
        # sequences -- without this exclusion, a flat list of strings (e.g.
        # category labels) would be silently shredded into one "column" per
        # *character* instead of raising/treating them as a single column.
        if not isinstance(first, (str, bytes)) and (
            isinstance(first, (list, tuple)) or hasattr(first, "__len__")
        ):
            return _rows_to_columns(data)
        raise TypeError(
            "list input must be records (list of dicts) or rows (list of "
            "sequences); a flat list has no column name — pass a dict instead"
        )

    if _is_ndarray_2d(data):
        rows = (
            data
            if getattr(getattr(data, "dtype", None), "kind", None) == "M"
            else data.tolist()
        )
        return _rows_to_columns(rows)

    if hasattr(data, "to_dict"):  # generic, keep last (broad)
        d = data.to_dict()
        if isinstance(d, Mapping):
            return _mapping_to_columns(d, f"{type(data).__name__}.to_dict()")

    raise TypeError(
        f"unsupported data type {type(data).__name__!r}; pass a dict of columns, "
        "list of records, DataFrame, numpy array, or a DB cursor / (conn, query)"
    )
