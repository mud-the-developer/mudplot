"""Dependency-free table inspection and creation of editable native layers."""

from __future__ import annotations

import csv
import math
import re
from pathlib import Path
from typing import Any

from ._cli_result import KINDS, CliProblem
from ._ecdf import finite_number
from ._semantics import category_key, levels
from ._value_format import GRAMMAR, valid_value_format
from .api import plot
from .data import to_columns
from .io import _loads_json, _validate_json_value
from .spec import FigureSpec, SeriesStyleSpec, ThemeSpec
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
        row = 0
        for fields in reader:
            if not fields and len(names) > 1:
                continue  # a blank line; in one column it may be a missing value
            row += 1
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
        if date_like(values):
            entry["iso_dates"] = True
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


def _unique_bars(columns, position, group, facet=None):
    seen = set()
    for index, value in enumerate(columns[position]):
        cohort = columns[group][index] if group is not None else None
        if value is None or (group is not None and cohort is None):
            continue
        # Keep bool coordinates distinct from numeric ones, as native bars do.
        key = (type(value) is bool, value, type(cohort) is bool, cohort)
        if facet is not None:
            cell = columns[facet][index]
            key += (type(cell) is bool, cell)
        if key in seen:
            raise TableError(
                "repeated_bar",
                "Repeated bar position within group; supply one height per bar.",
                column=position,
                row=index + 1,
            )
        seen.add(key)


_DATE = re.compile(r"\d{4}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}.*)?")


def date_like(values) -> bool:
    """Whether a text column holds ISO dates, which need --date to be dates."""
    texts = [value for value in values if value is not None]
    return bool(texts) and all(
        isinstance(value, str) and _DATE.fullmatch(value) for value in texts
    )


def _reason(issue: str, columns, names) -> str | None:
    """An engine finding, unless it could repeat a cell of the table."""
    quoted = {a or b for a, b in re.findall(r"'([^']*)'|\"([^\"]*)\"", issue)}
    if quoted - names - {""} or re.search(r"\d\.\d|\de[+-]?\d", issue):
        return None
    cells = {v for name in names for v in columns[name] if isinstance(v, str) and v}
    if any(cell in issue for cell in cells - names):
        return None
    return issue.partition("): ")[2] or issue


def _names_categories(values) -> bool:
    """Text or booleans stand on category slots; numbers keep their position."""
    return any(isinstance(value, (str, bool)) for value in values)


def _same_walk(places, apart) -> bool:
    """Whether every line visits all named categories once and in the same order.

    ``apart`` holds the columns that divide the rows into lines. Only then do joined
    intervals, which follow the axis, draw the path that the rows give a line.
    """
    lines: dict = {}
    for place, *line in zip(places, *apart, strict=True):
        if place is None or None in line:
            return False
        lines.setdefault(tuple(map(category_key, line)), []).append(place)
    walks = [list(map(category_key, line)) for line in lines.values()]
    # The number 1 and the text "1" would share their name on the axis.
    names = set(map(str, next(iter(lines.values()))))
    return len(names) == len(set(walks[0])) == len(walks[0]) and all(
        walk == walks[0] for walk in walks
    )


def _check_bounds(columns, lower, upper, value):
    """Check supplied bounds where the message can name the row."""
    for name in (lower, upper):
        for row, item in enumerate(columns[name], 1):
            if item is not None and not finite_number(item):
                raise TableError(
                    "invalid_value",
                    "Bound must be a finite number.",
                    column=name,
                    row=row,
                )
    cells = zip(columns[value], columns[lower], columns[upper], strict=True)
    for row, (middle, low, high) in enumerate(cells, 1):
        if middle is None or (low is None and high is None):
            continue
        if low is None or high is None or not low <= middle <= high:
            raise TableError(
                "invalid_bounds",
                "Bounds must be given together and contain the value.",
                column=lower,
                row=row,
            )


def read_styles(path) -> dict[str, SeriesStyleSpec]:
    """Looks by series name from a JSON object."""
    from ._series_style import style_issues

    def problem(message):
        return CliProblem("invalid-styles", f"--series-styles: {message}", invalid=True)

    try:
        raw = _loads_json(Path(path).read_text(encoding="utf-8"))
    except ValueError:
        raise problem("expected UTF-8 JSON") from None
    if not isinstance(raw, dict) or not all(
        isinstance(style, dict) for style in raw.values()
    ):
        raise problem('expected an object such as {"Proposed": {"color": "#1F6AE1"}}')
    try:
        styles = {name: SeriesStyleSpec.from_dict(raw[name]) for name in raw}
    except (ValueError, TypeError) as error:
        raise problem(error) from None
    issues = style_issues(FigureSpec(theme=ThemeSpec(series_styles=styles)))
    if issues:
        raise problem("; ".join(issues))
    return styles


def _check_options(kind, roles, date, value_labels) -> None:
    """Reject options that the chosen kind would ignore."""

    def reject(option, message, code="invalid_role"):
        raise TableError(code, message, option=option)

    if kind not in KINDS:
        reject("kind", "Unknown chart kind.", "unknown_kind")
    for role in ("x", "y"):
        if roles[role] is None and not (role == "y" and kind in ("hist", "box")):
            reject(role, f"This chart requires --{role}.", "missing_role")
    if kind == "hist" and roles["y"] is not None:
        reject("y", "A histogram takes only --x.")
    if kind == "box" and roles["y"] is None and roles["group"] is not None:
        reject("group", "Grouped boxes require --x category and --y value.")
    for role, other in (("lower", "upper"), ("upper", "lower")):
        if roles[role] is None and roles[other] is not None:
            reject(role, f"Bounds also need --{role}.", "missing_role")
    if roles["lower"] is not None and kind not in ("interval", "line", "bar", "barh"):
        reject("lower", "--lower/--upper apply to interval, line, bar and barh.")
    if value_labels is not None:
        if kind in ("hist", "box"):
            reject("value-labels", "--value-labels does not apply to hist and box.")
        if not valid_value_format(value_labels):
            reject("value-labels", f"--value-labels must be {GRAMMAR}")
    if date is not None and kind in ("bar", "barh", "box"):
        reject("date", "--date does not apply to bars and boxes, which use categories.")
    if roles["facet"] is not None and kind == "barh":
        reject("facet", "--facet does not take barh; use bar or separate figures.")


def _check_cells(columns, kind, roles, place, value, dated) -> None:
    """Reject cells the chart would drop, merge or misread, naming the row."""
    x, y, group, facet = (roles[role] for role in ("x", "y", "group", "facet"))
    for name in (group, facet):
        for row, item in enumerate(() if name is None else columns[name], 1):
            if item is None:
                raise TableError(
                    "missing_group",
                    "Missing group; choose how to handle unassigned observations.",
                    column=name,
                    row=row,
                )
    for row, item in enumerate(() if kind == "hist" and dated else columns[value], 1):
        if item is not None and not finite_number(item):
            hint = " ISO dates need --date." if date_like(columns[value]) else ""
            raise TableError(
                "invalid_value",
                "Value must be a finite number." + hint,
                column=value,
                row=row,
            )
    if not any(
        columns[x][i] is not None and (y is None or columns[y][i] is not None)
        for i in range(len(columns[x]))
    ):
        raise TableError(
            "no_observations", "No complete observations for selected roles."
        )
    if roles["lower"] is not None:
        _check_bounds(columns, roles["lower"], roles["upper"], value)
    if kind in ("bar", "barh"):
        _unique_bars(columns, place, group, facet)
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
    if kind == "scatter" and not dated:
        _check_scatter_x(columns[x], x)


def _add_marks(chart, columns, kind, roles, horizontal, dated, labels) -> None:
    place, value = (roles[role] for role in ("yx" if horizontal else "xy"))
    value = value or place
    group, lower, upper = (roles[role] for role in ("group", "lower", "upper"))
    marks: dict[str, Any] = {} if labels is None else {"value_labels": labels}
    if kind in ("bar", "barh"):
        draw = chart.barh if kind == "barh" else chart.bar
        draw(place, value, group=group, geometry={}, **marks)
        if kind == "barh" and _names_categories(columns[place]):
            # The first table row reads first; empty edge categories stay in view.
            count = len({(type(v), v) for v in columns[place] if v is not None})
            chart.ylim(count - 0.5, -0.5)
    elif kind == "line":
        # ISO dates stay plain text, so that a date axis can still be declared.
        named = _names_categories(columns[place]) and not date_like(columns[place])
        named = named and not dated
        config = {"predictor": "categorical"} if named else None
        order = None
        if lower is not None and not named:
            chart.band(place, lower, upper, group=group)
        elif lower is not None:
            # Between names a band would state values that do not exist.
            bounds = {"lower": lower, "upper": upper, "group": group}
            apart = [columns[name] for name in (group, roles["facet"]) if name]
            if _same_walk(columns[place], apart):
                chart.interval(place, value, connect=True, **bounds, **marks)
                return
            order = levels(name for name in columns[place] if name is not None)
            chart.interval(place, value, dodge=0, order=order, **bounds)
        chart.line(place, value, group=group, line=config, order=order, **marks)
    elif kind == "scatter":
        chart.scatter(place, value, group=group, **marks)
    elif kind == "hist":
        # Outlines over common bins: heights compare and no group hides another.
        one = None if roles["facet"] is None else "bars"  # facets share their bins
        chart.hist(value, group=group, element=one if group is None else "step")
    elif kind == "box":
        chart.box(roles["x"], roles["y"], group=group)
    if kind == "interval" or (lower is not None and kind in ("bar", "barh")):
        if kind != "interval":
            marks = {}  # on the bars, beyond their intervals
        chart.interval(
            place,
            value,
            lower=lower,
            upper=upper,
            group=group,
            orient="h" if horizontal else "v",
            **marks,
        )


def _add_facets(chart, values, column: str, *, sized: bool) -> None:
    """At most three panels side by side, each about as large as one figure."""
    count = len({(type(value), value) for value in values})
    chart.facet(col=column, col_wrap=3 if count > 3 else None)
    for index, panel in enumerate(chart.spec.panels):
        value = panel.filters[column]
        if isinstance(value, str):  # A bare number would not say what it is.
            chart.labels(title=value, panel=index)
        if index % 3:  # All panels share the y axis named at the left.
            chart.labels(y="", panel=index)
    if not sized:
        chart.size((3.5, 5.2, 7.16)[min(count, 3) - 1], 0.5 + 2.1 * -(-count // 3))


def create_spec(
    columns,
    *,
    kind,
    x,
    y=None,
    group=None,
    lower=None,
    upper=None,
    facet=None,
    date=None,
    value_labels=None,
    size=None,
    legend=None,
    highlight=(),
    series_styles=None,
    layout_policy=None,
    style=None,
    stroke=None,
    title=None,
    xlabel=None,
    ylabel=None,
) -> FigureSpec:
    """Save only the selected source columns, without publishing unrelated cells."""
    _check_columns(columns)
    roles = {
        "x": x,
        "y": y,
        "group": group,
        "lower": lower,
        "upper": upper,
        "facet": facet,
    }
    _check_options(kind, roles, date, value_labels)
    for role, name in roles.items():
        if name is not None and name not in columns:
            raise TableError(
                "unknown_column", f"Unknown --{role} column.", option=role, column=name
            )
    # As for barh, categories in the vertical role are listed down the page.
    horizontal = kind == "barh" or (
        kind == "interval"
        and _names_categories(columns[y])
        and not _names_categories(columns[x])
    )
    value = x if y is None or horizontal else y
    place = y if horizontal else x
    dated = date is not None
    _check_cells(columns, kind, roles, place, value, dated)

    names = {name for name in roles.values() if name is not None}
    chart = plot({name: columns[name] for name in columns if name in names})
    unknown = None
    try:
        _add_marks(chart, columns, kind, roles, horizontal, dated, value_labels)
        if dated:
            chart.date_axis("y" if horizontal else "x", timezone=date)
        if style is not None:
            chart.style(style)
        if stroke is not None:
            chart.stroke(stroke)
        if size is not None:
            chart.size(*size)
        if series_styles is not None:
            chart.series_styles(series_styles)
        if layout_policy is not None:
            chart.layout_policy(layout_policy)
        chart.labels(x=xlabel, y=ylabel, title=None if facet else title)
        if facet is not None:
            _add_facets(chart, columns[facet], facet, sized=size is not None)
            if title is not None:
                chart.suptitle(title)
            if group is not None and legend is None:
                legend = "outside top"
        if legend is not None and legend.startswith("outside") and facet is not None:
            chart.shared_legend(legend)
        elif legend is not None:
            location = "best" if legend == "none" else legend
            for panel in range(len(chart.spec.panels)):
                chart.legend(legend != "none", location=location, panel=panel)
        issues = validate(chart.spec)
        if highlight and not issues:
            try:
                chart.highlight(*highlight)
            except ValueError:
                unknown = "must name a series of this chart"
            else:
                issues = validate(chart.spec)
                if any("rename one of them" in issue for issue in issues):
                    unknown = "names both a number or boolean and a text group"
                    issues = []
    except (ValueError, TypeError, OverflowError) as error:
        issues = [str(error)]
    if issues:
        # Engine diagnostics may contain category or group values.
        reasons = [r for issue in issues if (r := _reason(issue, columns, names))]
        message = "Selected data are invalid for this chart."
        if reasons:
            message = f"{message} {reasons[0].rstrip('.')}."
        raise TableError("invalid_chart", message, kind=kind)
    if unknown:
        raise TableError(
            "unknown_series",
            f"--highlight {unknown}.",
            option="highlight",
        )
    return chart.spec
