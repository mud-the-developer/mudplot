"""Dependency-free table inspection and creation of editable native layers."""

from __future__ import annotations

import csv
import math
import re
from pathlib import Path

from ._cli_result import KINDS, CliProblem
from ._ecdf import finite_number
from .api import plot
from .data import to_columns
from .io import _loads_json, _validate_json_value
from .spec import FigureSpec
from .validate import validate

# Infer a type for the whole column. Leading zeroes, whitespace and mixed text
# are significant: never turn just the numeric-looking subset into numbers.
_DECIMAL = re.compile(
    r"[+-]?(?:(?:0|[1-9][0-9]*)(?:\.[0-9]*)?|\.[0-9]+)(?:[Ee][+-]?[0-9]+)?"
)
_TYPES = {str: "string", int: "integer", float: "number", bool: "boolean"}


class TableError(CliProblem):
    """A cell-value-free diagnostic with a machine-readable location."""

    def __init__(self, code: str, message: str, **location):
        super().__init__(code, message, location=location, invalid=True)


def _check_name(name):
    if not isinstance(name, str) or not name.strip():
        raise TableError("invalid_header", "Column names must be nonblank strings.")
    try:
        _validate_json_value({name: None})
    except ValueError:
        raise TableError("invalid_header", "Column name cannot be saved.") from None


def _check_columns(columns):
    rows = None
    for name, values in columns.items():
        _check_name(name)
        if not isinstance(values, list):
            raise TableError("invalid_column", "Column must be an array.", column=name)
        if rows is None:
            rows = len(values)
        elif len(values) != rows:
            raise TableError(
                "row_width", "Columns must have equal lengths.", column=name
            )
        for row, value in enumerate(values, 1):
            if value is None:
                continue
            if type(value) not in _TYPES or (
                type(value) is float and not math.isfinite(value)
            ):
                raise TableError(
                    "invalid_cell",
                    "Expected a finite JSON scalar or null.",
                    column=name,
                    row=row,
                )


def _table_float(token: str) -> float:
    number = float(token)
    if not math.isfinite(number) or (
        number == 0 and any(c in "123456789" for c in token.lower().partition("e")[0])
    ):
        raise ValueError("decimal is outside the supported range")
    return number


def _json_columns(source):
    try:
        data = _loads_json(source.read(), parse_float=_table_float)
    except ValueError:
        raise TableError("invalid_json", "Invalid UTF-8 JSON table.") from None
    if isinstance(data, dict):
        columns = data
    elif isinstance(data, list):
        names = None
        for row, record in enumerate(data, 1):
            if not isinstance(record, dict) or not record:
                raise TableError(
                    "invalid_record", "Expected a nonempty record.", row=row
                )
            if names is None:
                names = record.keys()
            elif record.keys() != names:
                raise TableError(
                    "row_width", "Record keys differ; use explicit nulls.", row=row
                )
        columns = to_columns(data)
    else:
        raise TableError("invalid_table", "Expected a JSON column map or record list.")
    _check_columns(columns)
    return columns


def _infer_column(values, name):
    if not all(value is None or _DECIMAL.fullmatch(value) for value in values):
        return
    for index, value in enumerate(values):
        if value is None:
            continue
        try:
            if "." in value or "e" in value.lower():
                values[index] = _table_float(value)
            else:
                values[index] = int(value)
        except ValueError:
            raise TableError(
                "numeric_range",
                "Number outside the supported range; use --text for IDs.",
                column=name,
                row=index + 1,
            ) from None


def _delimited_columns(source, delimiter, text, missing):
    reader = csv.reader(source, delimiter=delimiter, strict=True)
    try:
        names = next(reader, [])
        if not names or len(names) != len(set(names)):
            raise TableError("invalid_header", "Expected a header with distinct names.")
        for name in names:
            _check_name(name)
        columns: dict[str, list] = {name: [] for name in names}
        for name in text:
            if name not in columns:
                raise TableError(
                    "unknown_column", "Unknown --text column.", column=name
                )
        missing = {"", *missing}
        for row, fields in enumerate(reader, 1):
            if len(fields) != len(names):
                raise TableError("row_width", "Row width differs from header.", row=row)
            for name, value in zip(names, fields, strict=True):
                columns[name].append(None if value in missing else value)
    except csv.Error:
        raise TableError(
            "invalid_csv", "Malformed delimited table.", line=reader.line_num
        ) from None
    for name, values in columns.items():
        if name not in text:
            _infer_column(values, name)
    return columns


def read_table(path, *, format=None, text=(), missing=()) -> dict[str, list]:
    """Read a named rectangular table. CSV overrides never coerce native JSON."""
    path = Path(path)
    fmt = path.suffix[1:].lower() if format is None else format
    if fmt not in ("csv", "tsv", "json"):
        raise TableError("unknown_format", "Select csv, tsv or json with --format.")
    if fmt == "json" and (text or missing):
        raise TableError(
            "invalid_option", "--text and --missing apply only to CSV/TSV."
        )
    try:
        with path.open(encoding="utf-8-sig", newline="") as source:
            if fmt == "json":
                return _json_columns(source)
            delimiter = "," if fmt == "csv" else "\t"
            return _delimited_columns(source, delimiter, set(text), missing)
    except UnicodeDecodeError:
        raise TableError("invalid_encoding", "Table must use UTF-8.") from None


def describe(columns) -> dict:
    """Report observed column types and null counts, never cell contents."""
    _check_columns(columns)
    summary = []
    for name, values in columns.items():
        types = {_TYPES[type(v)] for v in values if v is not None}
        if not types:
            kind = "null"
        elif len(types) == 1:
            kind = next(iter(types))
        elif types == {"integer", "number"}:
            kind = "number"
        else:
            kind = "mixed"
        entry = {"name": name, "type": kind, "missing": values.count(None)}
        if kind == "mixed":
            entry["types"] = sorted(types)
        summary.append(entry)
    return {"rows": len(next(iter(columns.values()), ())), "columns": summary}


def _boolean_number_collision(values):
    """First row where numeric equality would pool two distinct JSON types."""
    types = {}
    for row, value in enumerate(values, 1):
        if value in (0, 1):
            boolean = type(value) is bool
            if types.setdefault(value, boolean) != boolean:
                return row
    return None


def _check_scatter_x(values, name):
    # The native scatter renderer treats a float-convertible text axis as
    # coordinates. "01" and "1" would then silently coincide on the figure.
    if not any(isinstance(value, str) for value in values):
        if (row := _boolean_number_collision(values)) is not None:
            raise TableError(
                "ambiguous_axis",
                "Boolean and numeric identifiers would share an x coordinate.",
                column=name,
                row=row,
            )
        return
    try:
        for value in values:
            if value is not None:
                float(value)
    except (ValueError, OverflowError):
        # The renderer registers str(value) on a categorical axis. Keep mixed
        # inputs when their displayed identifiers remain distinct.
        if any(v is not None and not isinstance(v, str) for v in values):
            labels = {}
            for row, value in enumerate(values, 1):
                if value is not None and labels.setdefault(str(value), value) != value:
                    raise TableError(
                        "ambiguous_axis",
                        "Distinct identifiers would share a scatter category.",
                        column=name,
                        row=row,
                    ) from None
        return
    raise TableError(
        "ambiguous_axis",
        "Scatter would interpret text identifiers as numeric x coordinates; "
        "use a numeric x column or a chart with explicit categories.",
        column=name,
    )


def _unique_bars(columns, position, group):
    seen = set()
    for index, value in enumerate(columns[position]):
        cohort = columns[group][index] if group is not None else None
        if value is None or (group is not None and cohort is None):
            continue
        # Keep bool coordinates distinct from numeric ones, as native bars do.
        key = (type(value) is bool, value, type(cohort) is bool, cohort)
        if key in seen:
            raise TableError(
                "repeated_bar",
                "Repeated bar position within group; supply one height per bar.",
                column=position,
                row=index + 1,
            )
        seen.add(key)


def create_spec(
    columns,
    *,
    kind,
    x,
    y=None,
    group=None,
    style=None,
    stroke=None,
    title=None,
    xlabel=None,
    ylabel=None,
) -> FigureSpec:
    """Save only the selected source columns, without publishing unrelated cells."""
    _check_columns(columns)
    if kind not in KINDS:
        raise TableError("unknown_kind", "Unknown chart kind.", option="kind")
    if x is None or (y is None and kind not in ("hist", "box")):
        role = "x" if x is None else "y"
        raise TableError("missing_role", f"This chart requires --{role}.", option=role)
    if kind == "hist" and y is not None:
        raise TableError("invalid_role", "A histogram takes only --x.", option="y")
    if kind == "box" and y is None and group is not None:
        raise TableError(
            "invalid_role",
            "Grouped boxes require --x category and --y value.",
            option="group",
        )
    for role, name in (("x", x), ("y", y), ("group", group)):
        if name is not None and name not in columns:
            raise TableError(
                "unknown_column", f"Unknown --{role} column.", option=role, column=name
            )
    if group is not None:
        for row, item in enumerate(columns[group], 1):
            if item is None:
                raise TableError(
                    "missing_group",
                    "Missing group; choose how to handle unassigned observations.",
                    column=group,
                    row=row,
                )
    value = x if y is None or kind == "barh" else y
    for row, item in enumerate(columns[value], 1):
        if item is not None and not finite_number(item):
            raise TableError(
                "invalid_value", "Value must be a finite number.", column=value, row=row
            )
    if not any(
        columns[x][i] is not None and (y is None or columns[y][i] is not None)
        for i in range(len(columns[x]))
    ):
        raise TableError(
            "no_observations", "No complete observations for selected roles."
        )
    if kind in ("bar", "barh"):
        _unique_bars(columns, y if kind == "barh" else x, group)
    # Legacy group masks use equality: True == 1 and False == 0.
    if (
        group is not None
        and kind in ("scatter", "line", "hist")
        and (row := _boolean_number_collision(columns[group])) is not None
    ):
        raise TableError(
            "ambiguous_group",
            "Boolean and numeric groups would merge.",
            column=group,
            row=row,
        )
    if kind in ("line", "scatter"):
        for row, item in enumerate(columns[x], 1):
            if type(item) in (int, float) and not finite_number(item):
                raise TableError(
                    "numeric_range",
                    "Coordinate is outside the plotting range.",
                    column=x,
                    row=row,
                )
    if kind == "scatter":
        _check_scatter_x(columns[x], x)

    chart = plot({name: columns[name] for name in (x, y, group) if name is not None})
    try:
        if kind in ("line", "scatter", "bar", "barh"):
            assert y is not None  # required role checked above
            if kind == "barh":
                chart.barh(y, x, group=group)
            elif kind == "bar":
                chart.bar(x, y, group=group, geometry={})
            elif kind == "line":
                categorical = any(isinstance(v, (str, bool)) for v in columns[x])
                config = {"predictor": "categorical"} if categorical else None
                chart.line(x, y, group=group, line=config)
            else:
                chart.scatter(x, y, group=group)
        elif kind == "hist":
            chart.hist(x, group=group)
        else:
            chart.box(x, y, group=group)
        if style is not None:
            chart.style(style)
        if stroke is not None:
            chart.stroke(stroke)
        spec = chart.labels(x=xlabel, y=ylabel, title=title).spec
        issues = validate(spec)
    except (ValueError, TypeError, OverflowError):
        raise TableError(
            "invalid_chart", "Selected data are invalid for this chart.", kind=kind
        ) from None
    if issues:
        # Engine diagnostics may contain category or group values.
        raise TableError(
            "invalid_chart", "Selected data are invalid for this chart.", kind=kind
        )
    return spec
