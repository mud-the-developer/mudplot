"""Pure spec validation: catch mistakes early with clear, agent-friendly errors.

Returns a list of human-readable issue strings instead of raising, so callers
(agents, dashboards, tests) can decide whether to warn or abort. ``render()``
uses this to fail fast with a helpful message instead of a raw ``KeyError``.
"""

from __future__ import annotations

import math
from dataclasses import fields, replace
from itertools import pairwise
from numbers import Real
from typing import cast
from urllib.parse import urlsplit

from ._axis_options import (
    NEW_SCALES,
    SCALES,
    effective_panels,
)
from ._axis_options import (
    axis_issues as axis_option_issues,
)
from ._axis_options import (
    panel_issues as axis_panel_issues,
)
from ._boxen import advanced_boxen, boxen_issues
from ._categorical import (
    DISTRIBUTION_TYPES,
    MAX_SWARM_POINTS,
    MAX_VIOLIN_POINTS,
    category_axis_mode,
    distribution_columns,
    distribution_rows,
    native_category_geometry,
    swarm_semantic_issues,
)
from ._cluster import cluster_issues
from ._components import _color, component_issues
from ._density import DENSITY_TYPES, density_adapter, density_issues
from ._ecdf import ECDF_STATS, ecdf_config, ecdf_groups, ecdf_rows, finite_mass
from ._facet import (
    RAW_HUE_TYPES,
    ordered_group_columns,
    panel_columns,
    panel_filter_issues,
    panel_rows,
)
from ._grid_field import prepare_grid, uses_grid
from ._heatmap import heatmap_issues
from ._histogram import (
    HISTOGRAM_BIN_RULES,
    HISTOGRAM_ELEMENTS,
    HISTOGRAM_MULTIPLES,
    HISTOGRAM_STATS,
    MAX_BIVARIATE_BINS,
    MAX_HISTOGRAM_BINS,
    NORMALIZED_STATS,
    histogram_rows,
)
from ._kde import kde_rows
from ._kde import option_issues as kde_option_issues
from ._kde2d import MAX_KDE2D_ROWS, kde2d_config, kde2d_rows
from ._kde2d import option_issues as kde2d_option_issues
from ._lanes import LANE_TYPES, advanced_lanes, plan_lanes
from ._letter_value import option_issues as letter_value_option_issues
from ._line import (
    MAX_LINE_WORK,
    categorical_predictor,
    known_line_work,
    line_data_issues,
    line_option_issues,
)
from ._matrix_budget import MatrixAdmission
from ._native_geometry import NATIVE_Y2_TYPES
from ._regression import MAX_REGRESSION_ROWS
from ._regression import group_issues as regression_group_issues
from ._regression import option_issues as regression_option_issues
from ._regression import weighted_option_issues as regression_weight_issues
from ._semantics import (
    MARKERS,
    MAX_ROWS,
    ROLE_LAYER_TYPES,
    category_key,
    semantic_rows,
    shared_scale_issues,
)
from ._semantics import axis_issues as semantic_axis_issues
from ._semantics import data_issues as semantic_data_issues
from ._series_style import style_issues, value_axis_first
from ._shared_guides import requested_scope_ids, shared_guide_issues
from ._spatial import SPATIAL_TYPES, admit_spatial, uses_spatial, validate_camera
from ._stairs import advanced_stairs, plan_stairs
from ._stat import (
    COUNT_SCOPES,
    COUNT_STATS,
    ESTIMATORS,
    INTERVAL_METHODS,
    LABEL_FORMATS,
    MAX_ADVANCED_STAT_CELLS,
    MAX_ADVANCED_STAT_ROWS,
    MAX_BOOTSTRAPS,
    STAT_LAYER_TYPES,
    explicit_line_inference,
    is_missing,
    new_stat_request,
    stat_config,
    stat_key,
    usable_rows,
)
from ._strip import categorical_strip, strip_option_issues
from ._style_names import is_color, is_hatch, is_line_style, is_marker
from ._tri_field import TRI_TYPES, admit_triangles
from ._value_format import GRAMMAR as VALUE_GRAMMAR
from ._value_format import valid_value_format
from ._vector import admit_vector, uses_vector
from ._violin_options import MAX_INNER_OBSERVATIONS, advanced_violin, violin_issues
from ._violin_options import option_issues as violin_option_issues
from .capabilities import LAYER_TYPES, PALETTE_PRESETS, PROJECTIONS
from .spec import (
    MAX_FIGURE_LAYERS,
    MAX_FIGURE_PANELS,
    BivariateBinsSpec,
    ECDFSpec,
    FigureSpec,
    HistogramSpec,
    KDE2DSpec,
    KDESpec,
    LayerSpec,
    SemanticSpec,
    StatSpec,
)

__all__ = ["assert_valid", "validate"]

_AXIS_SCALES = set(SCALES)
LEGEND_LOCATIONS = {
    "best",
    "upper right",
    "upper left",
    "lower left",
    "lower right",
    "right",
    "center left",
    "center right",
    "lower center",
    "upper center",
    "center",
    "outside right",
    "outside top",
    "outside bottom",
    "direct",
}
LABEL_PLACES = {
    "hline": ("left", "center", "right"),
    "vline": ("bottom", "center", "top"),
}
_VALUE_LABEL_TYPES = {"bar", "barh", "errorbar", "line", "scatter"}
_PALETTE_KINDS = ("qualitative", "sequential", "diverging")
_FORMAT_CHARACTERS = set(".,ov^<>12348sp*hH+xDd|_PX-:bgrcmykwC0123456789")
# Columns that raw layers draw as plain numbers.
_NUMBER_FIELDS = {
    "line": ("y",),
    "scatter": ("y",),
    "bar": ("y",),
    "errorbar": ("y",),
    "band": ("y", "y2"),
    "stripplot": ("y",),
    "pie": ("y",),
    "line3d": ("x", "y", "z"),
    "scatter3d": ("x", "y", "z"),
}
_SHARE_MODES = {"none", "all", "row", "col"}
_CMAP_KINDS = {"sequential", "diverging"}
_LAYER_AXES = {"y", "y2"}
_DRAWSTYLES = {"default", "steps", "steps-pre", "steps-mid", "steps-post"}
# layer types whose renderer actually honours ``layer.axis`` (routes to the
# secondary y-axis); unsupported categorical/matrix families stay primary-only.
_AXIS_ROUTABLE_TYPES = {
    "hist",
    "kde",
    "ecdf",
    "kde2d",
    "ecdf2d",
    "rug",
    "swarmplot",
    "box",
    "violin",
    "boxenplot",
    "line",
    "lineplot",
    "stem",
    "stairs",
    "eventplot",
    "broken_barh",
    "regplot",
    "scatter",
    "stripplot",
    "stackplot",
    "hist2d",
    "hexbin",
    "quiver",
    "barbs",
    "bar",
    "barplot",
    "pointplot",
    "countplot",
    "errorbar",
    "band",
    "hline",
    "vline",
    "text",
    "annotate",
} | NATIVE_Y2_TYPES
_COLUMN_FIELDS = (
    "x",
    "y",
    "y2",
    "yerr",
    "xerr",
    "y_lower",
    "y_upper",
    "group",
    "weights",
    "c",
    "u",
    "v",
    "z",
    "w",
)
_VALID_SPINE_CHARS = set("LRTB")
_POINT_TYPES = {"text", "annotate"}  # layers whose ``at``/``to`` is [x, y]
_MATRIX_LAYER_TYPES = {
    "heatmap",
    "clustermap",
    "contour",
    "contourf",
    "surface",
    "wireframe",
}
_CMAP_LAYER_TYPES = {
    "heatmap",
    "clustermap",
    "contour",
    "contourf",
    "surface",
    "hist2d",
    "kde",
    "kde2d",
    "ecdf2d",
    "hexbin",
}
_BIVARIATE_DENSITY_TYPES = {"hist2d", "hexbin"}
_POLAR_TYPES = {"line", "scatter", "bar"}
# layer types that only make sense on a projection="3d" panel
_3D_ONLY_TYPES = SPATIAL_TYPES | {
    "scatter3d",
    "line3d",
    "surface",
    "wireframe",
    "trisurf",
    "quiver3d",
}


def _check_column(cols: dict, name: str | None, where: str, issues: list[str]):
    if name is None:
        return
    if name not in cols:
        issues.append(
            f"{where}: column {name!r} not found in data (available: {sorted(cols)})"
        )


def _check_data_integrity(spec: FigureSpec, issues: list[str]) -> set[str]:
    """All columns (and each matrix's rows) must be row-aligned in length.

    A mudplot figure treats ``data.columns`` as one implicit table; silently
    mismatched lengths would otherwise surface as confusing numpy broadcast
    errors (or, worse, silently misaligned data) deep inside rendering.
    """
    cols = spec.data.columns
    if cols:
        lengths = {name: len(vals) for name, vals in cols.items()}
        distinct = set(lengths.values())
        if len(distinct) > 1:
            issues.append(f"data.columns have mismatched lengths: {lengths}")

    nullable = set()
    for name, matrix in spec.data.matrices.items():
        row_lengths = {len(row) for row in matrix}
        if len(row_lengths) > 1:
            issues.append(
                f"data.matrices[{name!r}] has jagged rows (lengths: "
                f"{sorted(row_lengths)})"
            )
        if any(value is None for row in matrix for value in row):
            nullable.add(name)
            if any(
                value is not None and not _finite(value)
                for row in matrix
                for value in row
            ):
                issues.append(
                    f"data.matrices[{name!r}] needs finite numbers or actual null"
                )
    return nullable


def _check_figure_names(spec, issues: list[str]) -> None:
    """Names the renderer would otherwise be the first to refuse."""
    from .theme import JOURNAL_PROFILES

    theme, palette = spec.theme, spec.theme.palette
    if spec.journal is not None and (
        not isinstance(spec.journal, str)
        or spec.journal.lower() not in JOURNAL_PROFILES
    ):
        issues.append(
            f"unknown journal {spec.journal!r}; choose from {sorted(JOURNAL_PROFILES)}"
        )
    if palette.kind not in _PALETTE_KINDS:
        issues.append(f"palette kind must be one of {_PALETTE_KINDS}")
    for name, values, valid in (
        ("palette.colors", palette.colors, is_color),
        ("markers", theme.markers, is_marker),
        ("line_styles", theme.line_styles, is_line_style),
        ("hatches", theme.hatches, is_hatch),
    ):
        if not isinstance(values, (list, tuple)):
            continue
        issues.extend(
            f"theme.{name}: {value!r} is not a {name.rpartition('.')[2].rstrip('s')}"
            for value in values
            if not valid(value)
        )


def _check_style_names(layer, where: str, issues: list[str]) -> None:
    for name in ("color", "edge_color", "error_color"):
        value = getattr(layer, name)
        if value and not is_color(value):
            issues.append(f"{where}: {name} {value!r} is not a colour name or hex code")
    if layer.marker is not None and not (
        is_marker(layer.marker)
        # Raw error bars read this field as a short format such as "o-".
        or (
            layer.type == "errorbar"
            and isinstance(layer.marker, str)
            and set(layer.marker) <= _FORMAT_CHARACTERS
        )
    ):
        issues.append(f"{where}: marker {layer.marker!r} is not a marker")
    if layer.line_style is not None and not is_line_style(layer.line_style):
        issues.append(f"{where}: line_style {layer.line_style!r} is not a line style")


def _check_numbers(cols, layer, panel, where: str, issues: list[str]) -> None:
    """Text in a value column of a raw layer, unless its axis reads dates."""
    turned = layer.orient == "h" and layer.type in ("band", "line")
    axis = panel.x if turned else panel.y2 if layer.axis == "y2" else panel.y
    if axis is not None and axis.temporal is not None:
        return
    for name in _NUMBER_FIELDS.get(layer.type, ()):
        column = getattr(layer, name)
        if isinstance(column, str) and not all(map(_numeric, cols.get(column, ()))):
            issues.append(f"{where}: column {column!r} must hold numbers")


def _numeric(value) -> bool:
    if value is None or type(value) in (int, float, bool):
        return True
    try:
        float(value)  # numeric-looking text is read as a number
    except (TypeError, ValueError, OverflowError):
        return False
    return True


def _check_hue_order(columns, layer, where: str, issues: list[str]) -> None:
    """An order that names no existing group would draw an empty panel.

    Facet cells may lack every listed group, so this reads the whole column.
    """
    if not isinstance(layer.group, str) or not isinstance(
        layer.hue_order, (list, tuple)
    ):
        return
    try:
        listed = {category_key(value) for value in layer.hue_order}
        found = [v for v in columns.get(layer.group, ()) if not is_missing(v)]
        if found and listed.isdisjoint(map(category_key, found)):
            issues.append(
                f"{where}: hue_order matches no value of {layer.group!r}; "
                "numbers and text are different groups"
            )
    except (TypeError, ValueError):
        return  # reported by the order's own checks


def _check_levels(layer, where: str, issues: list[str]) -> None:
    levels = layer.levels
    if levels is None or (type(levels) is int and levels >= 0):
        return  # 0 is an older spelling of the default; typed grids have their limit
    smallest = 2 if layer.type == "contourf" else 1
    if (
        not isinstance(levels, (list, tuple))
        or len(levels) < smallest
        or not all(_finite(value) for value in levels)
        or any(a >= b for a, b in pairwise(levels))
    ):
        issues.append(
            f"{where}: levels must be a count of at least 1 or at least {smallest} "
            "increasing numbers"
        )


def _check_value_labels(layer, panel, where: str, issues: list[str]) -> None:
    """Labels that write supplied numbers at their marks."""
    if type(layer.value_labels) is not bool:
        issues.append(f"{where}: value_labels must be boolean")
    if not valid_value_format(layer.label_format):
        issues.append(f"{where}: label_format must be {VALUE_GRAMMAR}")
    if not layer.value_labels:
        return
    if panel.projection != "2d":
        issues.append(f"{where}: value_labels need a 2d panel")
    if layer.semantics is not None or layer.c is not None:
        issues.append(f"{where}: value_labels cannot join mapped colours or sizes")
    axis = panel.y2 if layer.axis == "y2" else panel.y
    if value_axis_first(layer):
        axis = panel.x
    if axis is not None and axis.temporal is not None:
        issues.append(f"{where}: value_labels write numbers; this axis holds dates")
    geometry = layer.bar_geometry
    if geometry is not None and (
        geometry.labels is not None or geometry.value_format is not None
    ):
        issues.append(
            f"{where}: use value_labels or the labels of bar_geometry, not both"
        )


def _check_point(layer, field_name: str, where: str, issues: list[str]) -> None:
    val = getattr(layer, field_name, None)
    if val is None:
        return
    try:
        valid = len(val) == 2 and all(_finite(value) for value in val)
    except TypeError:
        valid = False
    if not valid:
        issues.append(f"{where}: {field_name!r} must be [x, y] finite numbers")


def _finite(value) -> bool:
    if not isinstance(value, Real) or isinstance(value, bool):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _check_uncertainty(
    cols, layer, where: str, issues: list[str], *, selection=None
) -> None:
    """Validate supplied errors without inferring their statistical meaning."""
    for field_name in ("yerr", "xerr"):
        name = getattr(layer, field_name)
        if (
            isinstance(name, str)
            and name in cols
            and any(
                not _finite(v) or v < 0
                for i, v in enumerate(cols[name])
                if selection is None or (i < len(selection) and selection[i])
            )
        ):
            issues.append(
                f"{where}: {field_name} values must be finite, nonnegative "
                "error magnitudes"
            )

    has_lower = layer.y_lower is not None
    has_upper = layer.y_upper is not None
    if has_lower != has_upper:
        issues.append(f"{where}: y_lower and y_upper must be supplied together")
    if (has_lower or has_upper) and layer.yerr is not None:
        issues.append(f"{where}: use yerr OR y_lower/y_upper, not both")
    names = (layer.y, layer.y_lower, layer.y_upper)
    if (
        has_lower
        and has_upper
        and all(isinstance(name, str) and name in cols for name in names)
    ):
        values = [cols[name] for name in names]
        if len({len(column) for column in values}) == 1:
            for i, (center, lower, upper) in enumerate(zip(*values, strict=True)):
                if selection is not None and (i >= len(selection) or not selection[i]):
                    continue
                if not all(_finite(v) for v in (center, lower, upper)):
                    issues.append(
                        f"{where}: y/y_lower/y_upper values must be finite numbers"
                    )
                    break
                if not lower <= center <= upper:
                    issues.append(
                        f"{where}: interval must satisfy y_lower <= y <= y_upper"
                    )
                    break
                if not all(_finite(v) for v in (center - lower, upper - center)):
                    issues.append(f"{where}: interval error magnitudes must be finite")
                    break

    for field_name in ("capsize", "capthick", "error_line_width", "line_width"):
        value = getattr(layer, field_name)
        if value is not None and (not _finite(value) or value < 0):
            issues.append(f"{where}: {field_name} must be finite and nonnegative")
    if layer.type in {"bar", "barplot", "countplot"}:
        width = layer.bar_width
        if width is not None and (not _finite(width) or width <= 0):
            issues.append(f"{where}: bar_width must be positive and finite")
    for field_name in ("error_color", "edge_color"):
        value = getattr(layer, field_name)
        if value is not None and (not isinstance(value, str) or not value.strip()):
            issues.append(f"{where}: {field_name} must be a non-empty color string")


def _check_category_order(levels, name, where, issues, *, typed=False) -> None:
    if levels is None:
        return
    if not isinstance(levels, (list, tuple)) or not levels:
        issues.append(f"{where}: {name} must be a nonempty array of category levels")
        return
    seen, labels = set(), set()
    for value in levels:
        if not isinstance(value, (str, bool)) and not _finite(value):
            issues.append(f"{where}: {name} levels must be strings or finite scalars")
            return
        identity = stat_key(value) if typed else value
        if identity in seen or str(value) in labels:
            issues.append(
                f"{where}: {name} levels must be unique without label collisions"
            )
            return
        seen.add(identity)
        labels.add(str(value))


def _check_histogram_layer(cols, layer, panel, where, issues) -> None:
    config = layer.histogram
    if layer.semantics is None and (
        layer.colorbar
        or layer.clabel is not None
        or layer.cmap_kind != "sequential"
        or layer.line_style is not None
    ):
        issues.append(
            f"{where}: histogram semantic colour and dash options require SemanticSpec"
        )
    if config is None:
        if any(
            getattr(layer, name) != getattr(LayerSpec(), name)
            for name in (
                "hue_order",
                "orient",
                "edge_color",
                "line_width",
            )
        ):
            issues.append(f"{where}: histogram options require HistogramSpec")
        return  # Legacy density/group/alpha/bin behavior is intentionally unchanged.
    if not isinstance(config, HistogramSpec):
        issues.append(f"{where}: histogram must be HistogramSpec or None")
        return
    if config.stat not in HISTOGRAM_STATS:
        issues.append(f"{where}: invalid histogram stat; expected {HISTOGRAM_STATS}")
    if config.multiple not in HISTOGRAM_MULTIPLES:
        issues.append(
            f"{where}: invalid histogram multiple; expected {HISTOGRAM_MULTIPLES}"
        )
    if (
        config.multiple in ("stack", "dodge", "fill")
        and layer.group is None
        and getattr(layer.semantics, "hue", None) is None
    ):
        issues.append(f"{where}: histogram multiple={config.multiple!r} requires group")
    if config.element not in HISTOGRAM_ELEMENTS:
        issues.append(
            f"{where}: invalid histogram element; expected {HISTOGRAM_ELEMENTS}"
        )
    for name in ("common_norm", "cumulative"):
        if type(getattr(config, name)) is not bool:
            issues.append(f"{where}: histogram {name} must be boolean")
    if config.fill is not None and type(config.fill) is not bool:
        issues.append(f"{where}: histogram fill must be boolean or None")
    if config.stat not in NORMALIZED_STATS and config.common_norm is False:
        issues.append(f"{where}: common_norm=False only applies to normalized stats")
    if config.stat == "frequency" and config.cumulative:
        issues.append(f"{where}: cumulative frequency is unsupported; use count")
    if type(layer.density) is not bool:
        issues.append(f"{where}: histogram density alias must be boolean")
    elif layer.density and config.stat != "density":
        issues.append(f"{where}: density=True conflicts with histogram stat")
    if config.weights is not None:
        if not isinstance(config.weights, str) or not config.weights:
            issues.append(f"{where}: histogram weights must be a nonempty column name")
        else:
            _check_column(cols, config.weights, where, issues)
    bins = layer.bins
    valid_bins = type(bins) is int and 1 <= bins <= MAX_HISTOGRAM_BINS
    if isinstance(bins, str):
        valid_bins = bins in (*HISTOGRAM_BIN_RULES, "discrete")
    if isinstance(bins, (list, tuple)):
        valid_bins = (
            2 <= len(bins) <= MAX_HISTOGRAM_BINS + 1
            and all(_finite(edge) for edge in bins)
            and all(a < b for a, b in pairwise(bins))
        )
    if not valid_bins:
        issues.append(
            f"{where}: histogram bins require 1..{MAX_HISTOGRAM_BINS} integer "
            "or finite increasing edges or a supported named/discrete rule"
        )
    if layer.orient not in ("v", "h"):
        issues.append(f"{where}: histogram orient must be v or h")
    _check_category_order(
        layer.hue_order, "hue_order", where, issues, typed=layer.semantics is not None
    )
    if layer.hue_order is not None and layer.group is None:
        issues.append(f"{where}: histogram hue_order requires group")
    allowed = set(LAYER_TYPES["hist"]["optional"]) | {
        "type",
        "x",
        "citation",
        "href",
        "references",
    }
    defaults = LayerSpec()
    for field in fields(LayerSpec):
        if field.name not in allowed and getattr(layer, field.name) != getattr(
            defaults, field.name
        ):
            issues.append(f"{where}: {field.name} is not supported for typed hist")
    if layer.line_width is not None and (
        not _finite(layer.line_width) or not 0 <= layer.line_width <= 1000
    ):
        issues.append(f"{where}: histogram line_width must be in [0,1000]")
    for name in ("color", "edge_color"):
        if getattr(layer, name) is not None and not _color(getattr(layer, name)):
            issues.append(f"{where}: histogram {name} must be bounded name or hex")
    value_axis, mass_axis = (
        (panel.x, panel.y) if layer.orient == "v" else (panel.y, panel.x)
    )
    if mass_axis.scale != "linear":
        issues.append(f"{where}: histogram height axis must be linear (zero bins)")
    if (
        value_axis.scale == "log"
        and isinstance(bins, (list, tuple))
        and valid_bins
        and bins[0] <= 0
    ):
        issues.append(f"{where}: log histogram bin edges must be positive")
    if config.element == "poly" and (
        (type(bins) is int and bins < 2)
        or (isinstance(bins, (list, tuple)) and len(bins) < 3)
    ):
        issues.append(f"{where}: histogram poly requires at least two bins")
    rows = histogram_rows(cols, layer)
    if any(not _finite(cols[layer.x][i]) for i in rows):
        issues.append(
            f"{where}: histogram observations must be finite numeric, not bool"
        )
    elif value_axis.scale == "log" and any(cols[layer.x][i] <= 0 for i in rows):
        issues.append(f"{where}: log histogram observations must be positive")
    if isinstance(bins, str) and bins == "discrete":
        from ._histogram_bins import discrete_bounds

        try:
            bounds = discrete_bounds([cols[layer.x][i] for i in rows])
            if config.element == "poly" and bounds is not None and bounds[2] < 2:
                issues.append(f"{where}: histogram poly requires at least two bins")
        except ValueError as error:
            issues.append(f"{where}: {error}")
    if config.weights is not None and any(
        not _finite(cols[config.weights][i]) or cols[config.weights][i] < 0
        for i in rows
    ):
        issues.append(
            f"{where}: histogram weights must be finite nonnegative, not bool"
        )
    if layer.group is not None and rows:
        groups = [cols[layer.group][i] for i in rows]
        if any(not isinstance(g, (str, bool)) and not _finite(g) for g in groups):
            issues.append(
                f"{where}: histogram groups must be strings or finite scalars"
            )
        else:
            _check_category_order(
                list(dict.fromkeys(groups)), "histogram groups", where, issues
            )


def _check_kde_layer(cols, layer, panel, where, issues) -> None:
    config = layer.kde
    if config is None:
        if any(
            getattr(layer, name) != getattr(LayerSpec(), name)
            for name in ("hue_order", "orient", "edge_color")
        ):
            issues.append(f"{where}: KDE options require KDESpec")
        return  # Preserve documented legacy curves/style/default bandwidth.
    if not isinstance(config, KDESpec):
        issues.append(f"{where}: kde must be KDESpec or None")
        return
    issues.extend(f"{where}: KDE {issue}" for issue in kde_option_issues(config))
    if config.weights is not None:
        if not isinstance(config.weights, str) or not config.weights:
            issues.append(f"{where}: KDE weights must be a nonempty column name")
        else:
            _check_column(cols, config.weights, where, issues)
    if layer.orient not in ("v", "h"):
        issues.append(f"{where}: KDE orient must be v or h")
    _check_category_order(layer.hue_order, "hue_order", where, issues)
    if layer.hue_order is not None and layer.group is None:
        issues.append(f"{where}: KDE hue_order requires group")
    allowed = set(LAYER_TYPES["kde"]["optional"]) | {
        "type",
        "x",
        "citation",
        "href",
        "references",
    }
    defaults = LayerSpec()
    for field in fields(LayerSpec):
        if field.name not in allowed and getattr(layer, field.name) != getattr(
            defaults, field.name
        ):
            issues.append(f"{where}: {field.name} is not supported for typed KDE")
    if layer.edge_color is not None and not config.fill:
        issues.append(f"{where}: KDE edge_color requires fill=True")
    for name in ("color", "edge_color"):
        if getattr(layer, name) is not None and not _color(getattr(layer, name)):
            issues.append(f"{where}: KDE {name} must be bounded name or hex")
    if layer.line_width is not None and (
        not _finite(layer.line_width) or not 0 <= layer.line_width <= 1000
    ):
        issues.append(f"{where}: KDE line_width must be in [0,1000]")
    if layer.line_style is not None and layer.line_style not in ("-", "--", ":", "-."):
        issues.append(f"{where}: KDE line_style must be -, --, : or -.")
    value_axis, density_axis = (
        (panel.x, panel.y) if layer.orient == "v" else (panel.y, panel.x)
    )
    if density_axis.scale != "linear":
        issues.append(f"{where}: KDE density/CDF axis must be linear")
    if (
        value_axis.scale == "log"
        and config.clip is not None
        and (
            isinstance(config.clip, (list, tuple))
            and len(config.clip) == 2
            and any(
                isinstance(v, (int, float)) and _finite(v) and v <= 0
                for v in config.clip
            )
        )
    ):
        issues.append(f"{where}: KDE log clip bounds must be positive")
    rows = kde_rows(cols, layer)
    if any(not _finite(cols[layer.x][i]) for i in rows):
        issues.append(f"{where}: KDE observations must be finite numeric, not bool")
    elif value_axis.scale == "log" and any(cols[layer.x][i] <= 0 for i in rows):
        issues.append(f"{where}: KDE log observations must be positive")
    if config.weights is not None and any(
        not _finite(cols[config.weights][i]) or cols[config.weights][i] < 0
        for i in rows
    ):
        issues.append(f"{where}: KDE weights must be finite nonnegative, not bool")
    if layer.group is not None and rows:
        groups = [cols[layer.group][i] for i in rows]
        if any(not isinstance(g, (str, bool)) and not _finite(g) for g in groups):
            issues.append(f"{where}: KDE groups must be strings or finite scalars")
        else:
            _check_category_order(
                list(dict.fromkeys(groups)), "KDE groups", where, issues
            )


def _check_kde2d_layer(cols, layer, panel, where, issues) -> None:
    config = kde2d_config(layer)
    if not isinstance(config, KDE2DSpec):
        issues.append(f"{where}: kde2d must be KDE2DSpec or None")
        return
    issues.extend(f"{where}: KDE2D {issue}" for issue in kde2d_option_issues(config))
    if config.weights is not None:
        if not isinstance(config.weights, str) or not config.weights:
            issues.append(f"{where}: KDE2D weights must be a nonempty column name")
        else:
            _check_column(cols, config.weights, where, issues)
    _check_category_order(layer.hue_order, "hue_order", where, issues)
    if layer.hue_order is not None and layer.group is None:
        issues.append(f"{where}: KDE2D hue_order requires group")
    allowed = set(
        LAYER_TYPES["kde2d"]["required"] + LAYER_TYPES["kde2d"]["optional"]
    ) | {
        "type",
        "citation",
        "href",
        "references",
    }
    defaults = LayerSpec()
    for field in fields(LayerSpec):
        if field.name not in allowed and getattr(layer, field.name) != getattr(
            defaults, field.name
        ):
            issues.append(f"{where}: {field.name} is not supported for KDE2D")
    if layer.edge_color is not None and not config.fill:
        issues.append(f"{where}: KDE2D edge_color requires fill=True")
    for name in ("color", "edge_color"):
        if getattr(layer, name) is not None and not _color(getattr(layer, name)):
            issues.append(f"{where}: KDE2D {name} must be bounded name or hex")
    if layer.line_width is not None and (
        not _finite(layer.line_width) or not 0 <= layer.line_width <= 1000
    ):
        issues.append(f"{where}: KDE2D line_width must be in [0,1000]")
    if layer.line_style is not None and layer.line_style not in ("-", "--", ":", "-."):
        issues.append(f"{where}: KDE2D line_style must be -, --, : or -.")
    rows = kde2d_rows(cols, layer)
    if len(rows) > MAX_KDE2D_ROWS:
        issues.append(f"{where}: KDE2D at most {MAX_KDE2D_ROWS} usable rows supported")
    for axis, name in ((panel.x, layer.x), (panel.y, layer.y)):
        if any(not _finite(cols[name][i]) for i in rows):
            issues.append(
                f"{where}: KDE2D observations must be finite numeric, not bool"
            )
        elif axis.scale == "log" and any(cols[name][i] <= 0 for i in rows):
            issues.append(f"{where}: KDE2D log observations must be positive")
    if (
        config.clip is not None
        and isinstance(config.clip, (list, tuple))
        and len(config.clip) == 2
    ):
        for axis, bound in zip((panel.x, panel.y), config.clip, strict=True):
            if (
                axis.scale == "log"
                and isinstance(bound, (list, tuple))
                and len(bound) == 2
                and any(
                    v is not None and _finite(v) and cast(float, v) <= 0 for v in bound
                )
            ):
                issues.append(f"{where}: KDE2D log clip bounds must be positive")
    if config.weights is not None and any(
        not _finite(cols[config.weights][i]) or cols[config.weights][i] < 0
        for i in rows
    ):
        issues.append(f"{where}: KDE2D weights must be finite nonnegative, not bool")
    if layer.group is not None and rows:
        groups = [cols[layer.group][i] for i in rows]
        if any(not isinstance(g, (str, bool)) and not _finite(g) for g in groups):
            issues.append(f"{where}: KDE2D groups must be strings or finite scalars")
        else:
            _check_category_order(
                list(dict.fromkeys(groups)), "KDE2D groups", where, issues
            )


def _check_ecdf_layer(cols, layer, panel, where, issues) -> None:
    if layer.ecdf is not None and not isinstance(layer.ecdf, ECDFSpec):
        issues.append(f"{where}: ecdf must be an ECDFSpec or None")
        return
    config = ecdf_config(layer)
    if config.stat not in ECDF_STATS:
        issues.append(f"{where}: ECDF stat must be proportion, percent or count")
    if type(config.complementary) is not bool:
        issues.append(f"{where}: ECDF complementary must be boolean")
    if config.weights is not None:
        if not isinstance(config.weights, str) or not config.weights:
            issues.append(f"{where}: ECDF weights must be a nonempty column name")
        else:
            _check_column(cols, config.weights, where, issues)
    if layer.orient not in ("v", "h"):
        issues.append(f"{where}: ECDF orient must be v or h")
    _check_category_order(layer.hue_order, "hue_order", where, issues)
    if layer.hue_order is not None and layer.group is None:
        issues.append(f"{where}: ECDF hue_order requires group")
    allowed = set(LAYER_TYPES["ecdf"]["optional"]) | {
        "type",
        "x",
        "citation",
        "href",
        "references",
    }
    defaults = LayerSpec()
    for field in fields(LayerSpec):
        if field.name not in allowed and getattr(layer, field.name) != getattr(
            defaults, field.name
        ):
            issues.append(f"{where}: {field.name} is not supported for ecdf")
    if layer.line_width is not None and (
        not _finite(layer.line_width) or not 0 <= layer.line_width <= 1000
    ):
        issues.append(f"{where}: ECDF line_width must be finite in [0,1000]")
    if layer.line_style is not None and layer.line_style not in ("-", "--", ":", "-."):
        issues.append(f"{where}: ECDF line_style must be -, --, : or -.")
    if layer.color is not None and not _color(layer.color):
        issues.append(f"{where}: ECDF color must be a bounded name or hex color")
    if layer.marker is not None and layer.marker not in MARKERS:
        issues.append(f"{where}: ECDF marker must be a named filled marker")
    if layer.marker_size is not None and (
        not _finite(layer.marker_size) or not 0 <= layer.marker_size <= 1000
    ):
        issues.append(f"{where}: ECDF marker_size must be in [0,1000] points")
    value_axis, mass_axis = (
        (panel.x, panel.y) if layer.orient == "v" else (panel.y, panel.x)
    )
    if mass_axis.scale != "linear":
        issues.append(f"{where}: ECDF cumulative mass axis must be linear (includes 0)")
    rows = ecdf_rows(cols, layer)
    valid = True
    for i in rows:
        value = cols[layer.x][i]
        if not _finite(value):
            issues.append(
                f"{where}: ECDF observations must be finite numbers, not bool"
            )
            valid = False
            break
        if value_axis.scale == "log" and value <= 0:
            issues.append(f"{where}: log ECDF observations must be positive")
            valid = False
            break
    if (
        config.weights is not None
        and rows
        and any(
            not _finite(cols[config.weights][i]) or cols[config.weights][i] < 0
            for i in rows
        )
    ):
        issues.append(f"{where}: ECDF weights must be finite nonnegative, not bool")
        valid = False
    if layer.group is not None and rows:
        groups = [cols[layer.group][i] for i in rows]
        if any(not isinstance(key, (str, bool)) and not _finite(key) for key in groups):
            issues.append(f"{where}: ECDF groups must be strings or finite scalars")
            valid = False
        else:
            _check_category_order(
                list(dict.fromkeys(groups)), "ECDF groups", where, issues
            )
    if valid and config.stat == "count" and config.weights is not None and rows:
        for group in ecdf_groups(cols, layer, rows):
            try:
                finite_mass(
                    cols[config.weights][i]
                    for i in rows
                    if layer.group is None or cols[layer.group][i] == group
                )
            except ValueError as exc:
                issues.append(f"{where}: {exc}")
                break


def _check_distribution_layer(
    cols, layer, where: str, issues: list[str], *, allow_empty: bool = False
) -> None:
    category, value, hue = distribution_columns(layer)
    from ._box import advanced_box

    selected_box = advanced_box(layer)
    selected_violin = advanced_violin(layer)
    selected_boxen = advanced_boxen(layer)
    if selected_violin or selected_boxen:
        from ._categorical import distribution_channels

        category, value, hue = distribution_channels(layer)
    if layer.orient not in ("v", "h"):
        issues.append(f"{where}: orient must be 'v' or 'h'")
    for name in ("width", "dodge", "gap", "line_width", "marker_size"):
        number = getattr(layer, name)
        if number is None:
            continue
        valid = _finite(number)
        if valid:
            valid = (
                (0 <= number < 1)
                if name == "gap"
                else (number > 0 if name == "width" else number >= 0)
            )
        if not valid:
            issues.append(f"{where}: invalid {name}; use a finite valid span/size")
    for name in ("notch", "showmeans", "showfliers", "showmedians", "showextrema"):
        if getattr(layer, name) is not None and type(getattr(layer, name)) is not bool:
            issues.append(f"{where}: {name} must be boolean or None")
    if layer.whis is not None:
        whis = layer.whis
        valid = _finite(whis) and whis >= 0
        if isinstance(whis, (list, tuple)):
            valid = (
                len(whis) == 2
                and all(_finite(v) for v in whis)
                and 0 <= whis[0] < whis[1] <= 100
            )
        if not valid:
            issues.append(
                f"{where}: whis must be a nonnegative IQR multiplier "
                "or an increasing percentile pair in [0, 100]"
            )
    if layer.bw_method is not None and not (
        (isinstance(layer.bw_method, str) and layer.bw_method in ("scott", "silverman"))
        or (
            isinstance(layer.bw_method, (int, float))
            and _finite(layer.bw_method)
            and layer.bw_method > 0
        )
    ):
        issues.append(
            f"{where}: bw_method must be scott, silverman or a positive factor"
        )
    if layer.points is not None and (
        type(layer.points) is not int or not 2 <= layer.points <= MAX_VIOLIN_POINTS
    ):
        issues.append(f"{where}: points must be an integer in 2..{MAX_VIOLIN_POINTS}")
    _check_category_order(layer.order, "order", where, issues)
    _check_category_order(layer.hue_order, "hue_order", where, issues)
    if layer.order is not None and category is None:
        issues.append(f"{where}: order requires a category column or legacy group")
    if layer.hue_order is not None and hue is None:
        issues.append(f"{where}: hue_order requires both y and group")
    if not layer.y and layer.dodge is not None:
        issues.append(f"{where}: dodge requires category/value columns")
    supported = set(
        LAYER_TYPES[layer.type]["required"] + LAYER_TYPES[layer.type]["optional"]
    )
    defaults = LayerSpec()
    for field in fields(LayerSpec):
        if field.name not in supported | {
            "type",
            "citation",
            "href",
            "references",
        } and getattr(layer, field.name) != getattr(defaults, field.name):
            issues.append(f"{where}: {field.name} is not supported for {layer.type}")
    valid_columns = True
    for name in (category, hue):
        if name is None:
            continue
        if not isinstance(name, str) or name not in cols:
            valid_columns = False
            continue
        seen = {}
        values = (
            [cols[name][i] for i in distribution_rows(cols, layer)]
            if selected_box
            or selected_violin
            or selected_boxen
            or (layer.type == "violin" and layer.weights is not None)
            else cols[name]
        )
        for v in values:
            if is_missing(v):
                continue
            if not isinstance(v, (str, bool)) and not _finite(v):
                issues.append(f"{where}: categories must be strings or finite scalars")
                valid_columns = False
                break
            key = str(v)
            if key in seen and seen[key] != v:
                issues.append(
                    f"{where}: category labels collide after string conversion"
                )
                valid_columns = False
                break
            seen[key] = v
    if not isinstance(value, str) or value not in cols:
        valid_columns = False
    elif any(
        not is_missing(v) and not _finite(v)
        for v in (
            [cols[value][i] for i in distribution_rows(cols, layer)]
            if selected_box
            or selected_violin
            or selected_boxen
            or (layer.type == "violin" and layer.weights is not None)
            else cols[value]
        )
    ):
        issues.append(f"{where}: observations must be finite numbers or missing")
        valid_columns = False
    if valid_columns and not allow_empty and not distribution_rows(cols, layer):
        issues.append(f"{where}: no usable observations after dropping missing rows")


def _check_violin_layer(cols, layer, panel, where, issues):
    if advanced_violin(layer):
        issues.extend(
            f"{where}: {issue}"
            for issue in violin_issues(
                cols, layer, panel, allow_empty=bool(panel.filters or panel.dropna)
            )
        )
        value_axis = panel.x if layer.orient == "h" else panel.y
        if (
            value_axis.scale == "log"
            and isinstance(layer.clip, (list, tuple))
            and any(
                _finite(value) and value <= 0
                for value in layer.clip
                if value is not None
            )
        ):
            issues.append(f"{where}: log-value clip bounds must be positive raw values")
        return
    issues.extend(f"{where}: {issue}" for issue in violin_option_issues(layer))
    rows = distribution_rows(cols, layer)
    if layer.weights is not None:
        if (
            isinstance(layer.weights, str)
            and layer.weights in cols
            and any(
                not _finite(cols[layer.weights][i]) or cols[layer.weights][i] < 0
                for i in rows
            )
        ):
            issues.append(
                f"{where}: violin weights must be finite nonnegative, not bool"
            )
        if len(rows) > MAX_INNER_OBSERVATIONS:
            issues.append(
                f"{where}: weighted violin supports at most {MAX_INNER_OBSERVATIONS} "
                "usable observations; no replication/sampling"
            )
    if (
        isinstance(layer.inner, str)
        and layer.inner in ("point", "stick")
        and (len(rows) > MAX_INNER_OBSERVATIONS)
    ):
        issues.append(
            f"{where}: point/stick inner supports at most {MAX_INNER_OBSERVATIONS} "
            "usable observations; no silent sampling"
        )
    if type(layer.split) is bool and layer.split:
        _category, _value, hue = distribution_columns(layer)
        if not layer.y or not isinstance(hue, str) or hue not in cols:
            issues.append(f"{where}: split requires category/value columns and hue")
        elif layer.hue_order is None:
            values = [cols[hue][i] for i in rows]
            if all(isinstance(v, (str, bool)) or _finite(v) for v in values) and (
                len(dict.fromkeys(values)) != 2
            ):
                issues.append(
                    f"{where}: split requires exactly two selected hue levels"
                )
        elif isinstance(layer.hue_order, (list, tuple)) and len(layer.hue_order) != 2:
            issues.append(f"{where}: split requires exactly two selected hue levels")
    value_axis = panel.x if layer.orient == "h" else panel.y
    if (
        value_axis.scale == "log"
        and isinstance(layer.clip, (list, tuple))
        and any(_finite(v) and v <= 0 for v in layer.clip if v is not None)
    ):
        issues.append(f"{where}: log-value clip bounds must be positive raw values")


def _check_distribution_scales(cols, layer, panel, where, issues):
    category, value, _hue = distribution_columns(layer)
    cat_axis = panel.y if layer.orient == "h" else panel.x
    val_axis = panel.x if layer.orient == "h" else panel.y
    if type(layer.native_scale) is not bool:
        issues.append(f"{where}: native_scale must be boolean")
    if layer.stat_scale not in ("data", "axis"):
        issues.append(f"{where}: stat_scale must be 'data' or 'axis'")
    # Preserve legacy one-column box/violin log axes at one-based positions.
    if (
        cat_axis.scale == "log"
        and not layer.native_scale
        and (layer.y or layer.type in {"swarmplot", "boxenplot"})
    ):
        issues.append(f"{where}: log category axis requires native_scale=True")
    rows = distribution_rows(cols, layer)
    if (
        val_axis.scale == "log"
        and isinstance(value, str)
        and value in cols
        and any(_finite(cols[value][i]) and cols[value][i] <= 0 for i in rows)
    ):
        issues.append(f"{where}: log-value observations must be positive")
    if type(layer.native_scale) is bool and layer.native_scale:
        if not isinstance(category, str) or category not in cols:
            issues.append(f"{where}: native_scale requires a category column")
            return
        values = [cols[category][i] for i in rows]
        if any(not _finite(v) for v in values):
            issues.append(f"{where}: native_scale requires numeric finite levels")
            return
        if layer.order is not None and not isinstance(layer.order, (list, tuple)):
            return
        levels = layer.order if layer.order is not None else list(dict.fromkeys(values))
        if levels or not (
            advanced_boxen(layer)
            or (
                layer.type in {"swarmplot", "stripplot", "box", "violin"}
                and (panel.filters or panel.dropna)
            )
        ):
            try:
                native_category_geometry(levels, cat_axis.scale)
            except ValueError as exc:
                issues.append(f"{where}: {exc}")
        width = (
            1.0
            if layer.type == "stripplot"
            else 0.8
            if layer.width is None
            else layer.width
        )
        if not _finite(width) or not 0 < width <= 1:
            issues.append(f"{where}: native width must be in (0,1]")
        if layer.dodge is not None and (
            not _finite(layer.dodge)
            or not _finite(width)
            or not 0 <= layer.dodge <= width
        ):
            issues.append(f"{where}: native dodge must be in [0,width]")


def _check_shared_category_scales(spec, colsn, issues):
    """Shared axes cannot silently mix incompatible coordinate declarations."""
    if type(colsn) is not int or colsn < 1:
        return  # Malformed layouts are already reported by validate().
    from ._layout import twin_value_issues

    issues.extend(twin_value_issues(spec))
    for axis_name in ("x", "y"):
        share = getattr(spec, f"share_{axis_name}")
        from ._layout import shared_groups

        if share != "none" and any(
            getattr(panel, axis_name).share_id is not None for panel in spec.panels
        ):
            issues.append(
                f"named shared {axis_name} axes cannot mix figure sharing modes"
            )
        for members in shared_groups(spec, axis_name):
            panels = [spec.panels[i] for i in members]
            if getattr(panels[0], axis_name).share_id is not None:
                bounds = [getattr(p, axis_name).limits for p in panels]
                valid = [
                    tuple(v)
                    for v in bounds
                    if isinstance(v, (list, tuple))
                    and len(v) == 2
                    and all(_finite(item) for item in v)
                ]
                if len(set(valid)) > 1:
                    issues.append(
                        f"named shared {axis_name} axes have conflicting limits"
                    )
            if len({getattr(p, axis_name).scale for p in panels}) > 1:
                issues.append(
                    f"shared {axis_name} axes have conflicting scale declarations"
                )
            from ._temporal import temporal_timezone
            from ._temporal_data import temporal_options

            clocks = []
            for panel in panels:
                config = getattr(panel, axis_name).temporal
                if config is None:
                    clocks.append(None)
                    continue
                try:
                    zone = temporal_timezone(temporal_options(config)["timezone"])
                    clocks.append(
                        0 if zone is None else zone.utcoffset(None).total_seconds()
                    )
                except ValueError:
                    pass  # The axis configuration error is already reported.
            if clocks and any(clock is not None for clock in clocks):
                if len(set(clocks)) > 1:
                    issues.append(
                        f"shared {axis_name} axes have conflicting "
                        "temporal declarations"
                    )
                continue  # Canonical day coordinates are numeric, never ordinal.
            axis_layers = [
                layer
                for panel in panels
                for layer in panel.layers
                if axis_name == "x" or layer.axis == "y"
            ]
            modes = set()
            for layer in axis_layers:
                if layer.type == "scatter" and layer.semantics is not None:
                    modes.add("native")
                role = category_axis_mode(layer)
                if role is not None and axis_name == role[0]:
                    modes.add(role[1])
            if len(modes) > 1:
                issues.append(
                    f"shared {axis_name} category axis mixes native and ordinal modes"
                )
            if "ordinal" in modes and any(
                layer.type == "hist" and layer.histogram is not None
                for layer in axis_layers
            ):
                issues.append(
                    f"typed histogram numeric {axis_name} axis cannot mix "
                    "ordinal categories"
                )
            if "ordinal" in modes and any(
                layer.type == "kde" and layer.kde is not None for layer in axis_layers
            ):
                issues.append(
                    f"typed KDE numeric {axis_name} axis cannot mix ordinal categories"
                )
            if "ordinal" in modes and any(
                layer.type == "kde2d" for layer in axis_layers
            ):
                issues.append(
                    f"KDE2D numeric {axis_name} axis cannot mix ordinal categories"
                )
            if "native" in modes:
                for panel in panels:
                    columns = spec.data.columns
                    if not panel_filter_issues(columns, panel):
                        columns = panel_columns(columns, panel)
                    for layer in panel.layers:
                        if layer.type not in {
                            "line",
                            "scatter",
                            "stripplot",
                            "bar",
                            "band",
                            "errorbar",
                        }:
                            continue
                        if layer.type == "scatter" and layer.semantics is not None:
                            # Its own contract validates selected numeric rows.
                            continue
                        try:
                            layer_columns = ordered_group_columns(columns, layer)
                        except ValueError:
                            layer_columns = columns
                        name = getattr(layer, axis_name)
                        if (axis_name != "y" or layer.axis == "y") and (
                            isinstance(name, str)
                            and name in layer_columns
                            and any(isinstance(v, str) for v in layer_columns[name])
                        ):
                            issues.append(
                                f"native {axis_name} category axis cannot "
                                "mix string series"
                            )


def _check_statistical_scales(cols, layer, panel, where, issues, *, allow_empty=False):
    """Pure positivity/native geometry contracts; derived bounds checked by effect."""
    cat_axis = (
        (panel.y2 if layer.axis == "y2" else panel.y)
        if layer.orient == "h"
        else panel.x
    )
    if cat_axis is None:
        return
    val_axis = (
        panel.x if layer.orient == "h" else panel.y2 if layer.axis == "y2" else panel.y
    )
    value_scale = "linear" if val_axis is None else val_axis.scale
    native = (
        layer.type == "lineplot" and not categorical_predictor(layer)
    ) or layer.native_scale
    if type(layer.native_scale) is not bool:
        issues.append(f"{where}: native_scale must be boolean")
    if layer.stat_scale not in ("data", "axis"):
        issues.append(f"{where}: stat_scale must be 'data' or 'axis'")
    temporal_secondary = (
        layer.orient == "v"
        and (
            cat_axis.temporal is not None
            or (val_axis is not None and val_axis.temporal is not None)
        )
        and layer.stat_scale == "data"
        and cat_axis.scale == "linear"
        and value_scale == "linear"
    )
    if (
        layer.axis == "y2"
        and (
            native
            or layer.stat_scale == "axis"
            or cat_axis.scale == "log"
            or value_scale == "log"
        )
        and not temporal_secondary
        and layer.type not in {"barplot", "pointplot", "lineplot"}
    ):
        issues.append(
            f"{where}: statistical native/log subset supports primary axes only"
        )
    if cat_axis.scale == "log" and not native:
        issues.append(f"{where}: log category axis requires native_scale=True")
    if layer.baseline is not None:
        if not _finite(layer.baseline):
            issues.append(f"{where}: baseline must be a finite raw-value number")
        if layer.stack and value_scale != "log":
            issues.append(
                f"{where}: explicit baseline is not supported for linear stacked counts"
            )
    if (
        value_scale == "log"
        and layer.type in {"barplot", "countplot"}
        and (
            layer.baseline is None or not _finite(layer.baseline) or layer.baseline <= 0
        )
    ):
        issues.append(
            f"{where}: log statistical bars require a positive explicit baseline"
        )
    if layer.stat is not None and not isinstance(layer.stat, StatSpec):
        return
    config = stat_config(layer)
    if (
        value_scale == "log"
        and layer.stat_scale == "axis"
        and (
            not isinstance(config.estimator, str)
            or config.estimator not in {"mean", "median", "min", "max"}
        )
    ):
        issues.append(
            f"{where}: axis log estimation supports mean/median/min/max, not sum/count"
        )
    advanced = new_stat_request(layer, panel)
    rows = usable_rows(cols, layer, advanced=advanced)
    if value_scale not in ("linear", "log") or cat_axis.scale not in ("linear", "log"):
        issues.append(
            f"{where}: statistical working coordinates support linear/log axes only"
        )
    if val_axis is not None and val_axis.temporal is not None:
        if config.estimator in {"sum", "count"}:
            issues.append(
                f"{where}: calendar-valued sum/count statistics are undefined"
            )
        if advanced and layer.type == "barplot" and layer.baseline is None:
            issues.append(
                f"{where}: NEW calendar response bars require an explicit baseline"
            )
    if (
        value_scale == "log"
        and config.estimator != "count"
        and (
            isinstance(layer.y, str)
            and layer.y in cols
            and any(_finite(cols[layer.y][i]) and cols[layer.y][i] <= 0 for i in rows)
        )
    ):
        issues.append(f"{where}: log-value observations must be positive")
    if type(native) is bool and native:
        if layer.order is not None and not isinstance(layer.order, (list, tuple)):
            return
        values = [cols[layer.x][i] for i in rows]
        if any(not _finite(v) for v in values):
            issues.append(
                f"{where}: native_scale requires numeric finite category levels"
            )
            return
        categories = (
            layer.order if layer.order is not None else list(dict.fromkeys(values))
        )
        empty_selected_panel = not categories and (
            layer.type == "lineplot"
            or allow_empty
            or (
                bool(panel.filters or panel.dropna)
                and all(len(values) == 0 for values in cols.values())
            )
        )
        if not empty_selected_panel:
            try:
                native_category_geometry(categories, cat_axis.scale)
            except ValueError as exc:
                issues.append(f"{where}: {exc}")
        if layer.type in {"barplot", "countplot"}:
            width = 0.8 if layer.bar_width is None else layer.bar_width
            if not _finite(width) or not 0 < width <= 1:
                issues.append(f"{where}: native bar_width must be in (0,1]")
        elif layer.dodge is not None and (
            not _finite(layer.dodge) or not 0 <= layer.dodge <= 1
        ):
            issues.append(f"{where}: native point dodge must be in [0,1]")


def _check_lineplot_layer(cols, layer, where, issues):
    if layer.semantics is None and layer.cmap_kind != "sequential":
        issues.append(f"{where}: cmap_kind requires numeric semantic hue")
    if type(layer.sort) is not bool:
        issues.append(f"{where}: lineplot sort must be boolean")
    if layer.error_style not in (None, "band", "bars"):
        issues.append(f"{where}: error_style must be band, bars or None")
    if layer.error_alpha is not None and (
        not _finite(layer.error_alpha) or not 0 <= layer.error_alpha <= 1
    ):
        issues.append(f"{where}: error_alpha must be finite in [0,1]")
    style = "band" if layer.error_style is None else layer.error_style
    if style == "band" and any(
        getattr(layer, name) is not None
        for name in ("error_line_width", "capsize", "capthick")
    ):
        issues.append(f"{where}: error_line_width/capsize/capthick require bars")
    if style == "bars" and layer.error_alpha is not None:
        issues.append(f"{where}: error_alpha requires band")
    if (
        (layer.stat is None or isinstance(layer.stat, StatSpec))
        and stat_config(layer).errorbar is None
        and any(
            getattr(layer, name) is not None
            for name in (
                "error_style",
                "error_alpha",
                "error_color",
                "error_line_width",
                "capsize",
                "capthick",
            )
        )
    ):
        issues.append(f"{where}: explicit interval styling requires errorbar")
    if layer.line_width is not None and (
        not _finite(layer.line_width) or not 0 <= layer.line_width <= 1000
    ):
        issues.append(f"{where}: line_width must be finite in [0,1000]")


def _check_statistical_layer(
    cols, layer, where: str, issues: list[str], *, allow_empty: bool = False, panel=None
) -> None:
    if layer.stat is not None and not isinstance(layer.stat, StatSpec):
        issues.append(f"{where}: stat must be a StatSpec or None")
        return
    config = stat_config(layer)
    advanced = new_stat_request(layer, panel)
    declared = explicit_line_inference(layer)
    selected_rows = usable_rows(cols, layer, advanced=advanced)
    if not isinstance(config.estimator, str) or config.estimator not in ESTIMATORS:
        issues.append(
            f"{where}: unknown estimator {config.estimator!r}; use {ESTIMATORS}"
        )
    if config.errorbar is not None and (
        not isinstance(config.errorbar, str) or config.errorbar not in INTERVAL_METHODS
    ):
        issues.append(f"{where}: unknown errorbar method {config.errorbar!r}")
    if layer.type == "countplot" and (
        config.estimator != "count" or config.errorbar is not None
    ):
        issues.append(
            f"{where}: countplot requires estimator='count' and errorbar=None"
        )
    if config.errorbar == "se" and config.estimator != "mean":
        issues.append(f"{where}: SE is sample-mean SEM; use estimator='mean' or CI")
    if config.estimator == "count" and config.errorbar is not None:
        issues.append(f"{where}: count estimator requires errorbar=None")
    if config.weights is not None and isinstance(config.estimator, str):
        allowed_intervals = (
            (None, "ci")
            if config.estimator == "sum"
            else (None,)
            if config.estimator == "count"
            else (None, "sd", "se", "pi", "ci")
            if config.estimator == "mean"
            else (None, "sd", "pi", "ci")
        )
        if config.errorbar not in allowed_intervals:
            issues.append(
                f"{where}: weighted estimator/interval combination is unsupported"
            )
    if config.units is not None and config.errorbar != "ci":
        issues.append(f"{where}: units require bootstrap CI")
    if not isinstance(config.normalize, str) or config.normalize not in COUNT_STATS:
        issues.append(f"{where}: unknown count normalization {config.normalize!r}")
    elif layer.type != "countplot" and config.normalize != "count":
        issues.append(f"{where}: count normalization is only supported for countplot")
    if (
        layer.type == "countplot"
        and layer.semantics is None
        and (layer.colorbar or layer.clabel is not None or layer.line_style is not None)
    ):
        issues.append(
            f"{where}: count semantic colour and dash options require SemanticSpec"
        )
    scope = config.normalize_scope
    if scope is not None and (not isinstance(scope, str) or scope not in COUNT_SCOPES):
        issues.append(f"{where}: unknown count normalization scope {scope!r}")
    elif scope is not None:
        if layer.type != "countplot":
            issues.append(
                f"{where}: normalization scope is only supported for countplot"
            )
        if scope != "all" and config.normalize == "count":
            issues.append(f"{where}: category/group scope requires normalized counts")
        if (
            scope == "group"
            and layer.group is None
            and getattr(layer.semantics, "hue", None) is None
        ):
            issues.append(f"{where}: group normalization scope requires group")
    for field_name in ("weights", "units"):
        name = getattr(config, field_name)
        if name is None:
            continue
        if not isinstance(name, str) or not name or name not in cols:
            issues.append(f"{where}: stat.{field_name} must name an existing column")
            continue
        values = (
            [
                cols[name][index]
                for index in selected_rows
                if not is_missing(cols[name][index])
            ]
            if advanced or declared
            else [v for v in cols[name] if not is_missing(v)]
        )
        if field_name == "weights":
            if any(not _finite(v) or v < 0 for v in values):
                issues.append(f"{where}: weights must be finite nonnegative numbers")
        elif any(not isinstance(v, (str, bool)) and not _finite(v) for v in values):
            issues.append(f"{where}: units must be strings or finite scalars")
    if config.level is not None:
        if not _finite(config.level) or config.level <= 0:
            issues.append(f"{where}: stat.level must be positive and finite")
        elif config.errorbar in ("pi", "ci") and config.level > 100:
            issues.append(f"{where}: PI/CI stat.level must be at most 100 percent")
        if config.errorbar is None:
            issues.append(f"{where}: stat.level requires an errorbar method")
    if (
        isinstance(config.n_boot, bool)
        or not isinstance(config.n_boot, int)
        or not 1 <= config.n_boot <= MAX_BOOTSTRAPS
    ):
        issues.append(f"{where}: stat.n_boot must be an integer in 1..{MAX_BOOTSTRAPS}")
    if (
        isinstance(config.seed, bool)
        or not isinstance(config.seed, int)
        or config.seed < 0
    ):
        issues.append(f"{where}: stat.seed must be a nonnegative integer")
    if layer.dodge is not None and (not _finite(layer.dodge) or layer.dodge < 0):
        issues.append(f"{where}: dodge must be finite and nonnegative")
    if layer.marker_size is not None and (
        not _finite(layer.marker_size) or layer.marker_size < 0
    ):
        issues.append(f"{where}: marker_size must be finite and nonnegative")
    if layer.orient not in ("v", "h"):
        issues.append(f"{where}: orient must be 'v' or 'h'")
    if (
        layer.orient == "h"
        and layer.axis == "y2"
        and layer.type not in {"barplot", "pointplot", "lineplot"}
    ):
        issues.append(f"{where}: horizontal statistical plots do not route to y2")
    if layer.gap is not None and (not _finite(layer.gap) or not 0 <= layer.gap < 1):
        issues.append(f"{where}: gap must be finite in [0, 1)")
    for name in ("stack", "value_labels"):
        if type(getattr(layer, name)) is not bool:
            issues.append(f"{where}: {name} must be boolean")
    if (
        not isinstance(layer.label_format, str)
        or layer.label_format not in LABEL_FORMATS
    ):
        issues.append(f"{where}: label_format must be one of {LABEL_FORMATS}")
    typed_order = advanced or declared or categorical_predictor(layer)
    _check_category_order(layer.order, "order", where, issues, typed=typed_order)
    _check_category_order(
        layer.hue_order, "hue_order", where, issues, typed=typed_order
    )
    if layer.hue_order is not None and layer.group is None:
        issues.append(f"{where}: hue_order requires group")

    # New statistical layers must not silently ignore unrelated primitive
    # settings. Legacy layer validation/serialization behavior is unchanged.
    supported = set(
        LAYER_TYPES[layer.type]["required"] + LAYER_TYPES[layer.type]["optional"]
    )
    defaults = LayerSpec()
    for field in fields(LayerSpec):
        if field.name not in supported | {"type", "citation", "href", "references"}:
            value = getattr(layer, field.name)
            if value is not None and value != getattr(defaults, field.name):
                issues.append(
                    f"{where}: {field.name} is not supported for {layer.type}"
                )

    selected = (
        selected_rows
        if advanced
        or declared
        or categorical_predictor(layer)
        or layer.semantics is not None
        else None
    )
    if advanced:
        if len(selected_rows) > MAX_ADVANCED_STAT_ROWS:
            issues.append(f"{where}: NEW selected statistical rows exceed10000")
        if not layer.native_scale and layer.type != "lineplot":
            categories = {stat_key(cols[layer.x][index]) for index in selected_rows}
            if len(categories) > 64:
                issues.append(f"{where}: NEW categorical category levels exceed64")
        if layer.group is not None:
            groups = {stat_key(cols[layer.group][index]) for index in selected_rows}
            if len(groups) > 64:
                issues.append(f"{where}: NEW categorical legacy hue levels exceed64")
        cells = {
            (
                stat_key(cols[layer.x][index]),
                stat_key(cols[layer.group][index]) if layer.group else None,
                tuple(
                    stat_key(cols[getattr(layer.semantics, role)][index])
                    for role in ("hue", "size", "style")
                    if layer.semantics is not None
                    and getattr(layer.semantics, role) is not None
                ),
            )
            for index in selected_rows
        }
        if len(cells) > MAX_ADVANCED_STAT_CELLS:
            issues.append(f"{where}: NEW drawn pointwise cells exceed256")
    for name in (layer.x, layer.group):
        if not isinstance(name, str) or name not in cols:
            continue
        seen = {}
        values = cols[name] if selected is None else [cols[name][i] for i in selected]
        for value in values:
            if is_missing(value):
                continue
            if not isinstance(value, (str, bool)) and not _finite(value):
                issues.append(f"{where}: categories must be strings or finite scalars")
                break
            label = str(value)
            if label in seen and seen[label] != value:
                issues.append(
                    f"{where}: category labels collide after string conversion"
                )
                break
            seen[label] = value
    if (
        layer.type != "countplot"
        and isinstance(layer.y, str)
        and layer.y in cols
        and any(
            not is_missing(v) and not _finite(v)
            for v in (
                cols[layer.y]
                if selected is None
                else [cols[layer.y][i] for i in selected]
            )
        )
    ):
        issues.append(f"{where}: observations must be finite numbers or missing")
    required = [layer.x] + ([layer.y] if layer.type != "countplot" else [])
    if (
        all(isinstance(name, str) and name in cols for name in required)
        and not allow_empty
        and not selected_rows
    ):
        issues.append(f"{where}: no usable observations after dropping missing rows")


def _stable_group_indices(values) -> list[tuple[object, list[int]]]:
    groups: list[tuple[object, list[int]]] = []
    positions: dict[object, int] = {}
    try:
        for index, key in enumerate(values):
            _ = hash(key)  # route lists/dicts to fallback before comparison
            if key != key:  # e.g. NaN: dict identity differs from explicit equality
                raise TypeError
            if key in positions:
                groups[positions[key]][1].append(index)
            else:
                positions[key] = len(groups)
                groups.append((key, [index]))
        return groups
    except TypeError:
        # ponytail: unusual unhashable/non-reflexive programmatic keys retain
        # the old O(n²) equality fallback; JSON scalar group keys stay linear.
        groups = []
        for index, key in enumerate(values):
            for existing, indices in groups:
                if key == existing:
                    indices.append(index)
                    break
            else:
                groups.append((key, [index]))
        return groups


def _check_discrete_options(layer, where, issues):
    allowed = (
        {"type", "citation", "href"}
        | set(LAYER_TYPES[layer.type]["required"])
        | set(LAYER_TYPES[layer.type]["optional"])
    )
    if layer.type == "swarmplot":
        allowed.add("references")
    defaults = LayerSpec()
    for field in fields(layer):
        if field.name not in allowed and getattr(layer, field.name) != getattr(
            defaults, field.name
        ):
            issues.append(f"{where}: {field.name} is not supported for {layer.type}")
    for name in ("line_width", "marker_size"):
        value = getattr(layer, name)
        if (
            name in allowed
            and value is not None
            and (not _finite(value) or not 0 <= value <= 1000)
        ):
            issues.append(f"{where}: {layer.type} {name} must be finite in [0,1000]")
    baseline = 0 if layer.baseline is None else layer.baseline
    if not _finite(baseline):
        issues.append(
            f"{where}: {layer.type} baseline must be finite numeric, not bool"
        )
        return None
    return baseline


def _check_rug_layer(cols, layer, panel, where, issues):
    _check_discrete_options(layer, where, issues)
    if panel.projection != "2d":
        issues.append(f"{where}: rug requires Cartesian 2-D axes")
    if layer.orient not in ("v", "h"):
        issues.append(f"{where}: rug orient must be v or h")
    if layer.width is not None and (
        not _finite(layer.width) or not 0 <= layer.width <= 1
    ):
        issues.append(
            f"{where}: rug height/width must be finite in [0,1] axes fraction"
        )
    if layer.line_style is not None and layer.line_style not in ("-", "--", "-.", ":"):
        issues.append(f"{where}: rug line_style must be a named dash pattern")
    if layer.semantics is None and (
        layer.colorbar or layer.clabel is not None or layer.cmap_kind != "sequential"
    ):
        issues.append(f"{where}: rug colour mapping requires semantic numeric hue")
    if layer.x not in cols or layer.semantics is not None:
        return
    axis = (
        (panel.y2 if layer.axis == "y2" else panel.y)
        if layer.orient == "h"
        else panel.x
    )
    values = [v for v in cols[layer.x] if not is_missing(v)]
    if any(not _finite(v) for v in values):
        issues.append(f"{where}: rug observations must be finite numeric, not bool")
    elif axis is not None and axis.scale == "log" and any(v <= 0 for v in values):
        issues.append(f"{where}: log rug observations must be positive")


def _check_stem_data(cols, layer, panel, where, issues, *, allow_empty=False):
    from ._stem import stem_axes, stem_group_levels, stem_has_fixed_order, stem_rows

    baseline = _check_discrete_options(layer, where, issues)
    if layer.orient not in ("v", "h"):
        issues.append(f"{where}: stem orient must be v or h")
    if layer.semantics is None and (
        layer.colorbar or layer.clabel is not None or layer.cmap_kind != "sequential"
    ):
        issues.append(f"{where}: stem colour mapping requires semantic numeric hue")
    if baseline is None or not all(
        isinstance(name, str) and name in cols for name in (layer.x, layer.y)
    ):
        return
    try:
        rows = stem_rows(cols, layer)
        stem_group_levels(cols, layer, rows)
    except ValueError as error:
        issues.append(f"{where}: {error}")
        return
    if not rows:
        if not (
            allow_empty or panel.filters or panel.dropna or stem_has_fixed_order(layer)
        ):
            issues.append(f"{where}: stem requires 1..{MAX_ROWS} selected rows")
        return
    x, y = cols[layer.x], cols[layer.y]
    if any(not _finite(x[i]) or not _finite(y[i]) for i in rows):
        issues.append(f"{where}: stem x/y must be finite numeric, not bool")
        return
    position_axis, value_axis = stem_axes(layer, panel)
    if (
        position_axis is not None
        and position_axis.scale == "log"
        and any(x[i] <= 0 for i in rows)
    ):
        issues.append(f"{where}: log stem positions must be positive")
    if (
        value_axis is not None
        and value_axis.scale == "log"
        and (baseline <= 0 or any(y[i] <= 0 for i in rows))
    ):
        issues.append(f"{where}: log stem heads and baseline must be positive")


def _check_interval_data(cols, layer, panel, where, issues):
    bottom = _check_discrete_options(layer, where, issues)
    if bottom is None or not all(
        isinstance(name, str) and name in cols for name in (layer.x, layer.y)
    ):
        return
    starts, durations = cols[layer.x], cols[layer.y]
    if len(starts) != len(durations):
        return
    if not 1 <= len(starts) <= MAX_ROWS:
        issues.append(f"{where}: broken_barh requires 1..{MAX_ROWS} intervals")
        return
    if any(not _finite(value) for value in [*starts, *durations]):
        issues.append(f"{where}: intervals must be finite numeric, not bool")
        return
    if any(duration <= 0 for duration in durations):
        issues.append(f"{where}: interval durations must be positive")
        return
    for start, duration in zip(starts, durations, strict=True):
        left = float(start)
        right = left + float(duration)
        if not _finite(right) or right <= left:
            issues.append(f"{where}: interval endpoints must be finite and distinct")
            break
    height = 1 if layer.width is None else layer.width
    if not _finite(height) or height <= 0:
        issues.append(f"{where}: band height must be finite positive, not bool")
        return
    lower = float(bottom)
    upper = lower + float(height)
    if not _finite(upper) or upper <= lower:
        issues.append(f"{where}: band endpoints must be finite and distinct")
    value_axis = panel.y2 if layer.axis == "y2" else panel.y
    if panel.x.scale not in ("linear", *NEW_SCALES) or (
        value_axis is not None and value_axis.scale not in ("linear", *NEW_SCALES)
    ):
        issues.append(
            f"{where}: broken_barh currently requires linear axes "
            "or N12 symlog/asinh/logit"
        )


def _check_eventplot_data(cols, layer, panel, where, issues):
    offset = _check_discrete_options(layer, where, issues)
    if offset is None or not isinstance(layer.x, str) or layer.x not in cols:
        return
    values = cols[layer.x]
    if not 1 <= len(values) <= MAX_ROWS:
        issues.append(f"{where}: eventplot requires 1..{MAX_ROWS} numeric events")
        return
    if any(not _finite(value) for value in values):
        issues.append(f"{where}: event positions must be finite numeric, not bool")
    length = 1 if layer.width is None else layer.width
    if not _finite(length) or length <= 0:
        issues.append(f"{where}: event length must be finite positive, not bool")
        return
    lower, upper = offset - length / 2, offset + length / 2
    if not _finite(lower) or not _finite(upper) or lower >= upper:
        issues.append(f"{where}: event endpoints must be finite and distinct")
    value_axis = panel.y2 if layer.axis == "y2" else panel.y
    if panel.x.scale not in ("linear", *NEW_SCALES) or (
        value_axis is not None and value_axis.scale not in ("linear", *NEW_SCALES)
    ):
        issues.append(
            f"{where}: eventplot currently requires linear axes "
            "or N12 symlog/asinh/logit"
        )


def _check_stairs_data(cols, layer, panel, where, issues):
    baseline = _check_discrete_options(layer, where, issues)
    if baseline is None or not isinstance(layer.x, str) or layer.x not in cols:
        return
    values = cols[layer.x]
    if not 1 <= len(values) <= MAX_ROWS:
        issues.append(f"{where}: stairs requires 1..{MAX_ROWS} supplied heights")
        return
    if any(not _finite(value) for value in values):
        issues.append(f"{where}: stairs heights must be finite numeric, not bool")
    edges = layer.bins
    if (
        not isinstance(edges, (list, tuple))
        or len(edges) != len(values) + 1
        or any(not _finite(value) for value in edges)
        or any(
            not left < right or not _finite(right - left)
            for left, right in pairwise(edges)
        )
    ):
        issues.append(
            f"{where}: stairs needs N+1 finite increasing edges "
            "with representable widths"
        )
    value_axis = panel.y2 if layer.axis == "y2" else panel.y
    if panel.x.scale not in ("linear", *NEW_SCALES) or (
        value_axis is not None and value_axis.scale not in ("linear", *NEW_SCALES)
    ):
        issues.append(
            f"{where}: stairs currently requires linear axes or N12 symlog/asinh/logit"
        )


def _check_regression_data(
    cols,
    layer,
    where: str,
    issues: list[str],
    *,
    allow_empty: bool = False,
    panel=None,
    source_ids=None,
) -> None:
    """Check each fitted group before NumPy reaches its linear-algebra path."""
    from ._regression import configured_regression, regression_data_issues

    if configured_regression(layer):
        issues.extend(
            f"{where}: {problem}"
            for problem in regression_data_issues(
                cols, layer, panel, source_ids=source_ids
            )
        )
        return
    x_values = cols[layer.x]
    y_values = cols[layer.y]
    if len(x_values) != len(y_values):
        return  # _check_data_integrity reports the shared-table mismatch
    if allow_empty and len(x_values) == 0:
        return
    config = layer.regression
    weight_problems = regression_weight_issues(config, layer.confidence, layer.weights)
    if weight_problems:
        issues.extend(f"{where}: {problem}" for problem in weight_problems)
        return
    weights = None
    if layer.weights is not None:
        if layer.weights not in cols or len(cols[layer.weights]) != len(x_values):
            return
        weights = cols[layer.weights]
    if config is not None:
        if regression_option_issues(config, layer.degree, layer.confidence):
            return
        if len(x_values) > MAX_REGRESSION_ROWS:
            issues.append(
                f"{where}: typed regression supports at most {MAX_REGRESSION_ROWS} rows"
            )
            return
    if layer.group is None:
        groups = [(None, list(range(len(x_values))))]
    else:
        group_values = cols[layer.group]
        if len(group_values) != len(x_values):
            return
        if layer.hue_order is None:
            groups = _stable_group_indices(group_values)
        else:
            groups = []
            for level in layer.hue_order:
                indices = [
                    i
                    for i, value in enumerate(group_values)
                    if category_key(value) == category_key(level)
                ]
                if indices:
                    groups.append((level, indices))

    if not groups:
        issues.append(f"{where}: regression requires observations")
        return

    response_axis = (
        None if panel is None else panel.y2 if layer.axis == "y2" else panel.y
    )
    temporal = panel is not None and (
        panel.x.temporal is not None
        or (response_axis is not None and response_axis.temporal is not None)
    )
    for key, indices in groups:
        suffix = f" group {key!r}" if layer.group is not None else ""
        pairs = [(x_values[i], y_values[i]) for i in indices]
        if temporal and weights is not None:
            if any(not _finite(weights[i]) or weights[i] < 0 for i in indices):
                issues.append(
                    f"{where}{suffix}: regression weights must be finite nonnegative"
                )
                continue
            pairs = [(x_values[i], y_values[i]) for i in indices if weights[i] > 0]
        if any(not _finite(value) for pair in pairs for value in pair):
            issues.append(f"{where}{suffix}: regression values must be finite numbers")
            continue
        if weights is not None and not temporal:
            if any(not _finite(weights[i]) or weights[i] < 0 for i in indices):
                issues.append(
                    f"{where}{suffix}: regression weights must be finite nonnegative"
                )
                continue
            pairs = [(x_values[i], y_values[i]) for i in indices if weights[i] > 0]
        try:
            distinct_x = len({x for x, _y in pairs})
        except TypeError:
            unique_x: list[object] = []
            for x, _y in pairs:
                if not any(x == seen for seen in unique_x):
                    unique_x.append(x)
            distinct_x = len(unique_x)
        if config is not None:
            issues.extend(
                f"{where}{suffix}: {problem}"
                for problem in regression_group_issues(config, pairs, distinct_x)
            )
            if panel is not None:
                response_axis = panel.y2 if layer.axis == "y2" else panel.y
                if panel.x.scale == "log" and any(x <= 0 for x, _y in pairs):
                    issues.append(
                        f"{where}{suffix}: log x axes require positive coordinates"
                    )
                if (
                    response_axis is not None
                    and response_axis.scale == "log"
                    and any(y <= 0 for _x, y in pairs)
                ):
                    issues.append(
                        f"{where}{suffix}: log y axes require positive coordinates"
                    )
        parameters = layer.degree + 1
        minimum = parameters + (layer.confidence is not None)
        if len(pairs) < minimum:
            issues.append(
                f"{where}{suffix}: degree {layer.degree} regression requires at "
                f"least {minimum} observations"
            )
        if distinct_x < parameters:
            issues.append(
                f"{where}{suffix}: degree {layer.degree} regression requires at "
                f"least {parameters} distinct x values"
            )


def _check_stackplot_data(cols, layer, where: str, issues: list[str]) -> None:
    """Require every stack to provide finite y values on the same x sequence."""
    x_values = cols[layer.x]
    y_values = cols[layer.y]
    group_values = cols[layer.group]
    if len(x_values) != len(y_values) or len(group_values) != len(x_values):
        return  # _check_data_integrity reports the shared-table mismatch
    groups = _stable_group_indices(group_values)
    if not groups:
        issues.append(f"{where}: stackplot requires observations")
        return

    reference_x = [x_values[i] for i in groups[0][1]]
    for key, indices in groups:
        if any(not _finite(y_values[i]) for i in indices):
            issues.append(f"{where} group {key!r}: stack values must be finite numbers")
        if [x_values[i] for i in indices] != reference_x:
            issues.append(
                f"{where} group {key!r}: every stack must use the same x sequence"
            )


# Reference metadata is substituted verbatim into a .pgf export, which the
# user's LaTeX then compiles -- so these are a trust boundary, not just a
# formatting concern: an unbalanced brace or a stray backslash would inject
# arbitrary markup into their document (and break the build at best).
#
# citation and href get different rules because they land in different
# places: a citation is only ever used as a \figcite{KEY} *argument*, which
# LaTeX uses purely for lookup (never typeset), so ordinary BibTeX-key
# characters like "_"/":"/"-" are fine -- only characters that could break
# out of that argument (braces/backslash/macro-prefix chars) are unsafe.
# href becomes a \href{URL}{...} argument, which hyperref itself reads with
# special "URL-safe" catcodes (the same trick \url uses), so ordinary URL
# punctuation ("_", "&", "#", "%", "?", "~") is fine there too. Braces,
# backslashes, controls, whitespace, relative links, and active/non-web URI
# schemes are unsafe for standalone SVG/PDF output.
_CONTROL_CHARS = {chr(i) for i in range(32)} | {"\x7f"}
_CITATION_UNSAFE = set("{}\\%$#&~^") | _CONTROL_CHARS
_HREF_UNSAFE = set("{}\\") | _CONTROL_CHARS


def _check_ref_field(
    field_name: str,
    value: str | None,
    unsafe: set,
    why: str,
    where: str,
    issues: list[str],
) -> bool:
    if value is None:
        return False
    if not isinstance(value, str) or not value.strip():
        issues.append(f"{where}: {field_name} must be a non-empty string")
        return False
    bad = sorted(unsafe & set(value))
    if bad:
        issues.append(f"{where}: {field_name} may not contain {''.join(bad)!r} ({why})")
        return False
    return True


def _check_href(href: str | None, where: str, issues: list[str]) -> None:
    valid = _check_ref_field(
        "href",
        href,
        _HREF_UNSAFE,
        "it is substituted into a LaTeX \\href{...} argument verbatim",
        where,
        issues,
    )
    if not valid or not isinstance(href, str):
        return
    if any(char.isspace() for char in href):
        issues.append(f"{where}: href may not contain whitespace")
        return
    try:
        parsed = urlsplit(href)
        hostname = parsed.hostname
        _ = parsed.port  # force validation of a declared port
    except ValueError:
        issues.append(f"{where}: href must be an absolute http, https, or mailto URI")
        return
    scheme = parsed.scheme.lower()
    valid_web = scheme in {"http", "https"} and bool(hostname)
    valid_mail = scheme == "mailto" and not parsed.netloc and bool(parsed.path)
    if not (valid_web or valid_mail):
        issues.append(f"{where}: href must be an absolute http, https, or mailto URI")


def _check_reference(
    citation: str | None, href: str | None, where: str, issues: list[str]
) -> None:
    _check_ref_field(
        "citation",
        citation,
        _CITATION_UNSAFE,
        "it is used as a BibTeX/\\figcite key argument",
        where,
        issues,
    )
    _check_href(href, where, issues)


def _check_axis(axis, where: str, issues: list[str]) -> None:
    if axis is None:
        return
    issues.extend(f"{where}: {problem}" for problem in axis_option_issues(axis))
    if axis.temporal is not None:
        from ._temporal import temporal_coordinates
        from ._temporal_data import temporal_options

        try:
            temporal_coordinates([], **temporal_options(axis.temporal))
        except ValueError as error:
            issues.append(f"{where}: {error}")
        if axis.scale != "linear":
            issues.append(f"{where}: temporal axes require a linear scale")
    if axis.share_id is not None and (
        not isinstance(axis.share_id, str)
        or not axis.share_id.strip()
        or len(axis.share_id) > 64
        or any(ord(char) < 32 for char in axis.share_id)
    ):
        issues.append(f"{where}: share_id must be a nonempty name up to 64 characters")
    if axis.scale not in _AXIS_SCALES:
        issues.append(f"{where}: invalid scale {axis.scale!r}")
    if axis.limits is not None:
        limits = axis.limits
        if (
            not isinstance(limits, (list, tuple))
            or len(limits) != 2
            or not all(_finite(v) for v in limits)
            or limits[0] == limits[1]
        ):
            issues.append(f"{where}: limits must contain two distinct finite numbers")
        elif axis.scale == "log" and any(v <= 0 for v in limits):
            issues.append(f"{where}: log limits must be positive")


def _check_theme_styles(theme, issues: list[str]) -> None:
    font, axes, grid, ticks = theme.font, theme.axes, theme.grid, theme.ticks
    if not isinstance(font.family, str) or not font.family.strip():
        issues.append("theme.font.family must be a non-empty string")
    for key in ("size", "label_size", "title_size", "tick_size"):
        value = getattr(font, key)
        if not _finite(value) or value <= 0:
            issues.append(f"theme.font.{key} must be positive and finite")
    if not isinstance(axes.spines, str):
        issues.append("theme.axes.spines must be a string")
    elif bad := set(axes.spines) - _VALID_SPINE_CHARS:
        issues.append(
            f"theme.axes.spines {axes.spines!r} has invalid "
            f"character(s) {sorted(bad)}; valid: L, R, T, B"
        )
    if not _finite(axes.spine_offset):
        issues.append("theme.axes.spine_offset must be finite")
    if grid.axis not in ("x", "y", "both"):
        issues.append("theme.grid.axis must be x, y or both")
    if not _finite(grid.alpha) or not 0 <= grid.alpha <= 1:
        issues.append("theme.grid.alpha must be finite and within [0, 1]")
    if ticks.direction not in ("in", "out", "inout"):
        issues.append("theme.ticks.direction must be in, out or inout")
    for name, value in (
        ("axes.line_width", axes.line_width),
        ("grid.line_width", grid.line_width),
        ("ticks.width", ticks.width),
        ("ticks.major_size", ticks.major_size),
        ("ticks.minor_size", ticks.minor_size),
    ):
        if not _finite(value) or value < 0:
            issues.append(f"theme.{name} must be nonnegative and finite")
    for name, flag in (
        ("font.use_tex", font.use_tex),
        ("grid.show", grid.show),
        ("ticks.top", ticks.top),
        ("ticks.right", ticks.right),
        ("ticks.minor_visible", ticks.minor_visible),
    ):
        if not isinstance(flag, bool):
            issues.append(f"theme.{name} must be a boolean")


def validate(spec: FigureSpec) -> list[str]:
    """Return a list of problems found in ``spec`` (empty = valid)."""
    from ._transforms import (
        axis_signatures,
        projects,
    )
    from ._transforms import (
        sharing_issues as transform_sharing_issues,
    )
    from .spec import SPEC_VERSION

    issues: list[str] = []
    cols = spec.data.columns
    source_columns = cols
    coordinate_views = (
        [{} for _ in spec.panels]
        if any(projects(layer) for panel in spec.panels for layer in panel.layers)
        else None
    )

    if spec.version != SPEC_VERSION:
        issues.append(
            f"unknown spec version {spec.version!r}; this mudplot understands "
            f"{SPEC_VERSION!r} (a spec built via FigureSpec.from_dict()/from_json() "
            "would have been migrated or rejected already -- this one was "
            "constructed directly with a mismatched version)"
        )

    if (
        not isinstance(spec.size, (list, tuple))
        or len(spec.size) != 2
        or not all(_finite(v) and v > 0 for v in spec.size)
    ):
        issues.append("size must contain two positive finite numbers")
    if not _finite(spec.dpi) or spec.dpi <= 0:
        issues.append("dpi must be a positive finite number")
    if spec.theme.redundant_encoding and (
        not spec.theme.markers or not spec.theme.line_styles or not spec.theme.hatches
    ):
        issues.append(
            "redundant encoding requires non-empty markers, line_styles and hatches"
        )
    if (
        spec.theme.palette.preset is not None
        and spec.theme.palette.preset not in PALETTE_PRESETS
    ):
        issues.append(
            f"unknown palette preset {spec.theme.palette.preset!r}; "
            f"choose from {sorted(PALETTE_PRESETS)}"
        )

    if spec.reference_measure_text is not None:
        if not spec.reference_measure_text.strip():
            issues.append("reference_measure_text must be a non-empty string")
        else:
            # Stripped back out (with its exact spelling) at PGF-substitution
            # time via a plain-text match against the saved .pgf -- which
            # only works if matplotlib's pgf backend wrote it back out
            # unescaped. Reuse the citation charset (same escaping risk).
            bad = sorted(_CITATION_UNSAFE & set(spec.reference_measure_text))
            if bad:
                issues.append(
                    f"reference_measure_text may not contain {''.join(bad)!r} "
                    "(matplotlib's PGF backend would escape it, breaking the "
                    "plain-text match used to strip it back out)"
                )

    if not spec.panels:
        issues.append("figure has no panels (spec.panels is empty)")

    if spec.share_x not in _SHARE_MODES:
        issues.append(
            f"invalid share_x {spec.share_x!r}; valid: {sorted(_SHARE_MODES)}"
        )
    if spec.share_y not in _SHARE_MODES:
        issues.append(
            f"invalid share_y {spec.share_y!r}; valid: {sorted(_SHARE_MODES)}"
        )

    from ._interval import PLACED, position
    from ._native_bars import bar_domains
    from ._native_geometry import extended_geometry
    from ._native_geometry import prepare as prepare_geometry
    from ._native_geometry import reserve as reserve_geometry
    from ._native_geometry import value_axes as geometry_value_axes

    geometry_budget = MatrixAdmission()
    pending_bars = {}

    _check_theme_styles(spec.theme, issues)
    _check_figure_names(spec, issues)
    from ._layout import LAYOUT_POLICIES
    from ._legend_style import figure_issues

    issues.extend(style_issues(spec))
    issues.extend(figure_issues(spec))
    if spec.layout_policy is not None and spec.layout_policy not in LAYOUT_POLICIES:
        issues.append(f"layout_policy must be one of {LAYOUT_POLICIES} or null")

    nullable_matrices = _check_data_integrity(spec, issues)
    if len({len(values) for values in cols.values()}) > 1:
        return issues  # every later check reads rows across columns
    from ._scalar_display import palette_issues, scalar_plans
    from .theme import CONTEXT_SCALES, STROKE_PROFILES

    issues.extend(palette_issues(spec.theme.palette))
    context = spec.theme.context
    if context is not None and (
        not isinstance(context, str) or context not in CONTEXT_SCALES
    ):
        issues.append("theme context must be paper, notebook, talk or poster")
    stroke = spec.theme.stroke
    if stroke is not None and (
        not isinstance(stroke, str) or stroke not in STROKE_PROFILES
    ):
        issues.append("theme stroke must be fine, regular or bold")

    n_panels = len(spec.panels)
    if n_panels > MAX_FIGURE_PANELS:
        issues.append(f"figure supports at most {MAX_FIGURE_PANELS} panels")
        return issues
    if sum(len(panel.layers) for panel in spec.panels) > MAX_FIGURE_LAYERS:
        issues.append(f"figure supports at most {MAX_FIGURE_LAYERS} total layers")
        return issues
    from ._layout import implicit_grid, layout_issues

    geometry_issues = layout_issues(spec)
    if geometry_issues:
        return issues + geometry_issues
    if not n_panels:
        return [*issues, "figure needs at least one panel"]
    rows, colsn = implicit_grid(spec)
    for name, expected in (("width_ratios", colsn), ("height_ratios", rows)):
        ratios = getattr(spec, name)
        if ratios is not None and (
            not isinstance(ratios, (list, tuple))
            or len(ratios) != expected
            or not all(_finite(v) and v > 0 for v in ratios)
        ):
            issues.append(f"{name} must contain {expected} positive finite entries")

    panels, axis_problems = effective_panels(spec)
    issues.extend(axis_problems)
    spec = replace(spec, panels=panels)
    issues.extend(shared_guide_issues(spec))
    known_new_line_work = 0
    guide_scopes = requested_scope_ids(spec)
    grid_budget = MatrixAdmission()

    for pi, panel in enumerate(spec.panels):
        where_axis = f"panel {pi}"
        filter_problems = panel_filter_issues(source_columns, panel)
        issues.extend(f"{where_axis}: {problem}" for problem in filter_problems)
        cols = (
            source_columns if filter_problems else panel_columns(source_columns, panel)
        )
        panel_data = cols
        issues.extend(
            f"{where_axis}: {problem}" for problem in axis_panel_issues(cols, panel)
        )
        _check_reference(
            panel.title_citation, panel.title_href, f"{where_axis} title", issues
        )
        for li, layer in enumerate(panel.layers):
            _check_reference(
                layer.citation, layer.href, f"{where_axis} layer {li}", issues
            )
            if layer.references:
                for key, ref in layer.references.items():
                    _check_reference(
                        ref.citation,
                        ref.href,
                        f"{where_axis} layer {li} reference[{key!r}]",
                        issues,
                    )
        for name in ("x", "y", "y2", "z"):
            axis = getattr(panel, name)
            _check_axis(axis, f"{where_axis} {name}", issues)
            if (
                axis is not None
                and axis.temporal is not None
                and (name == "z" or panel.projection != "2d")
            ):
                issues.append(f"{where_axis}: temporal axes require Cartesian x/y/y2")
            if (
                axis is not None
                and axis.share_id is not None
                and (
                    (
                        name not in ("x", "y")
                        and not (name == "y2" and panel.grid_cohort is True)
                    )
                    or panel.projection != "2d"
                )
            ):
                issues.append(
                    f"{where_axis}: named sharing supports primary Cartesian x/y only"
                )
        if panel.projection != "2d" and panel.y2 is not None:
            issues.append(f"{where_axis}: secondary y-axis requires projection='2d'")
        if panel.legend.location not in LEGEND_LOCATIONS:
            issues.append(
                f"{where_axis}: unknown legend location {panel.legend.location!r}"
            )
        from ._legend_style import legend_style_issues

        issues.extend(
            f"{where_axis}: {issue}" for issue in legend_style_issues(panel.legend)
        )
        bta = panel.legend.bbox_to_anchor
        if bta is not None and (len(bta) != 2 or not all(_finite(v) for v in bta)):
            issues.append(
                f"{where_axis}: legend bbox_to_anchor must be [x, y] finite numbers, "
                f"got {bta!r}"
            )
        tp = panel.title_position
        if tp is not None and (len(tp) != 2 or not all(_finite(v) for v in tp)):
            issues.append(
                f"{where_axis}: title_position must be [x, y] finite numbers, "
                f"got {tp!r}"
            )
        if panel.projection not in PROJECTIONS:
            issues.append(
                f"{where_axis}: invalid projection {panel.projection!r}; "
                f"valid: {sorted(PROJECTIONS)}"
            )
        if panel.z is not None and panel.projection != "3d":
            issues.append(
                f"{where_axis}: z-axis is configured but projection is "
                f'{panel.projection!r} (z only applies to "3d" panels)'
            )
        if panel.camera3d is not None:
            try:
                validate_camera(panel)
            except ValueError as error:
                issues.append(f"{where_axis}: {error}")

        for li, layer in enumerate(panel.layers):
            cols = panel_data
            order_valid = True
            where = f"panel {pi} layer {li} ({layer.type})"
            if layer.raw_guide_id is not None:
                from ._shared_guides import raw_guide_issues

                issues.extend(
                    f"{where}: {message}" for message in raw_guide_issues(layer)
                )
            if layer.type in RAW_HUE_TYPES and layer.hue_order is not None:
                try:
                    from ._regression import configured_regression

                    selected_columns = ordered_group_columns(cols, layer)
                    if not (layer.type == "regplot" and configured_regression(layer)):
                        cols = selected_columns
                    del selected_columns
                except ValueError as error:
                    issues.append(f"{where}: {error}")
                    order_valid = False
            if layer.type not in LAYER_TYPES:
                issues.append(
                    f"{where}: unknown layer type; valid: {sorted(LAYER_TYPES)}"
                )
                continue
            owned_empty_scope = (
                isinstance(layer.semantics, SemanticSpec)
                and isinstance(layer.semantics.scale_id, str)
                and layer.semantics.scale_id in guide_scopes
            )
            declaration_issues = line_option_issues(layer, panel)
            if declaration_issues:
                issues.extend(f"{where}: {problem}" for problem in declaration_issues)
                continue
            scoped_native = extended_geometry(layer)
            try:
                native_columns, selected = cols, None
                if scoped_native and (
                    layer.type in {"bar", "barh"} or layer.interval is not None
                ):
                    # Styles and labels are indexed by original source rows and
                    # spacing reads the whole column; use the same facet selection
                    # as render admission.
                    native_columns = source_columns
                    if not filter_problems and (panel.filters or panel.dropna):
                        selected = panel_rows(source_columns, panel)
                if scoped_native or layer.path_effects is not None:
                    reserve_geometry(geometry_budget, native_columns, layer)
                prepared = prepare_geometry(native_columns, layer, panel, selected)
                if isinstance(prepared, PLACED):
                    pending_bars[pi, li] = prepared
            except (ValueError, TypeError, KeyError, OverflowError) as error:
                issues.append(f"{where}: {error}")
                continue
            if layer.type == "spectrum":
                from ._spectrum import spectrum_issues

                for field_name in ("label", "clabel"):
                    _check_ref_field(
                        field_name,
                        getattr(layer, field_name),
                        set(),
                        "it labels a spectral artist",
                        where,
                        issues,
                    )
                if layer.color is not None and not _color(layer.color):
                    issues.append(
                        f"{where}: color must be a supported named/hex colour"
                    )
                if layer.clabel is not None and not layer.colorbar:
                    issues.append(f"{where}: clabel requires a spectrogram colourbar")
                if (
                    layer.citation is not None or layer.href is not None
                ) and not layer.label:
                    issues.append(f"{where}: spectral references require a line label")

                issues.extend(
                    f"{where}: {problem}"
                    for problem in spectrum_issues(source_columns, layer, panel)
                )
                continue
            if isinstance(layer.bins, str) and not (
                layer.type == "hist" and isinstance(layer.histogram, HistogramSpec)
            ):
                issues.append(f"{where}: named bins require a typed histogram")
                continue
            if isinstance(layer.bins, BivariateBinsSpec) and layer.type != "hist2d":
                issues.append(f"{where}: bivariate bins belong only to hist2d")
                continue
            field_adapter = layer.type in DENSITY_TYPES and density_adapter(
                layer, panel
            )
            if layer.type == "regplot":
                if layer.semantics is not None:
                    from ._regression_semantics import glyph_support

                    problems, _ = glyph_support(source_columns, layer, panel)
                    issues.extend(f"{where}: {issue}" for issue in problems)
                elif (
                    layer.edge_color is not None
                    or layer.colorbar
                    or layer.clabel is not None
                    or layer.cmap_kind != "sequential"
                ):
                    issues.append(
                        f"{where}: regression point outline/colour mapping "
                        "requires SemanticSpec"
                    )
            if (
                layer.type in ROLE_LAYER_TYPES
                and layer.type != "regplot"
                and layer.semantics is not None
            ) or field_adapter:
                target_issues = semantic_axis_issues(layer, panel)
                if target_issues:
                    issues.extend(f"{where}: {issue}" for issue in target_issues)
                    continue
            from ._temporal_data import prepare_temporal_layer

            scoped_stairs = advanced_stairs(layer, panel)
            scoped_lanes = advanced_lanes(layer, panel)
            scoped_grid = uses_grid(layer)
            scoped_tri = layer.type in TRI_TYPES
            scoped_vector = uses_vector(layer)
            scoped_spatial = uses_spatial(layer)
            temporal_selection = None
            if not (
                scoped_stairs
                or scoped_lanes
                or scoped_grid
                or scoped_tri
                or scoped_vector
                or scoped_spatial
                or scoped_native
            ):
                try:
                    cols, layer, temporal_selection = prepare_temporal_layer(
                        cols, layer, panel
                    )
                except ValueError as error:
                    issues.append(f"{where}: {error}")
                    continue
                if coordinate_views is not None:
                    for axis, signature in axis_signatures(cols, layer, panel):
                        coordinate_views[pi].setdefault(axis, set()).add(signature)
            if (
                scoped_grid
                or scoped_tri
                or scoped_vector
                or scoped_spatial
                or scoped_native
            ) and coordinate_views is not None:
                axes = (
                    geometry_value_axes(layer)
                    if scoped_native
                    else ("x", layer.axis)
                    if scoped_vector
                    else ("x", "y")
                )
                for axis in axes:
                    coordinate_views[pi].setdefault(axis, set()).add(())
            required = LAYER_TYPES[layer.type]["required"]
            for field_name in required:
                val = getattr(layer, field_name, None)
                if val is None or (isinstance(val, str) and val == ""):
                    issues.append(f"{where}: missing required field {field_name!r}")
            if (
                layer.type in {"hline", "vline"}
                and layer.value is not None
                and not _finite(layer.value)
            ):
                issues.append(f"{where}: value must be a finite number")

            if layer.type in _3D_ONLY_TYPES and panel.projection != "3d":
                issues.append(
                    f"{where}: {layer.type!r} requires panel.projection == "
                    f'"3d" (this panel is {panel.projection!r})'
                )
            elif panel.projection == "3d" and layer.type not in _3D_ONLY_TYPES:
                issues.append(
                    f"{where}: {layer.type!r} is not a 3-D layer type; a "
                    f'"3d" panel only supports {sorted(_3D_ONLY_TYPES)}'
                )
            elif panel.projection == "polar" and layer.type not in _POLAR_TYPES:
                issues.append(
                    f"{where}: {layer.type!r} is not supported on a polar panel; "
                    f"supported: {sorted(_POLAR_TYPES)}"
                )
            # Capabilities are the contract for which LayerSpec column-name
            # fields each layer actually interprets. Reject ignored fields and
            # malformed optional names before they become renderer KeyErrors.
            supported_fields = set(required) | set(LAYER_TYPES[layer.type]["optional"])
            if panel.grid_cohort is True:
                if layer.type == "scatter":
                    supported_fields.add("weights")
                elif layer.type == "hexbin":
                    supported_fields.update(
                        ("weights", "group", "hue_order", "line_width", "edge_color")
                    )
            layer_defaults = LayerSpec()
            for style_field in (
                "bar_width",
                "baseline",
                "stairs",
                "lane_step",
                "grid",
                "triangulation",
                "scalar_display",
                "vector",
                "spatial",
                "edge_color",
                "error_color",
                "error_line_width",
                "capthick",
                "stat",
                "semantics",
                "sort",
                "error_style",
                "error_alpha",
                "ecdf",
                "strip",
                "line",
                "pack_scope",
                "spectrum",
                "histogram",
                "histogram2d",
                "ecdf2d",
                "heatmap",
                "cluster",
                "regression",
                "kde",
                "kde2d",
                "dodge",
                "orient",
                "native_scale",
                "stat_scale",
                "order",
                "hue_order",
                "gap",
                "stack",
                "value_labels",
                "label_format",
                "label_at",
                "width",
                "warn_thresh",
                "k_depth",
                "width_method",
                "outlier_prop",
                "trust_alpha",
                "whis",
                "components",
                "boxen",
                "notch",
                "showmeans",
                "showfliers",
                "showmedians",
                "showextrema",
                "bw_method",
                "points",
                "inner",
                "split",
                "density_norm",
                "common_norm",
                "bw_adjust",
                "cut",
                "clip",
            ):
                if (
                    getattr(layer, style_field) != getattr(layer_defaults, style_field)
                    and style_field not in supported_fields
                ):
                    issues.append(
                        f"{where}: {style_field} is not supported for {layer.type}"
                    )
            for col_field in _COLUMN_FIELDS:
                val = getattr(layer, col_field, None)
                empty = val is None or (isinstance(val, str) and val == "")
                if col_field not in supported_fields:
                    if not empty:
                        issues.append(
                            f"{where}: {col_field} is not supported for {layer.type}"
                        )
                elif empty:
                    if (
                        col_field not in required
                        and val == ""
                        and not (col_field == "y" and layer.type in DISTRIBUTION_TYPES)
                    ):
                        issues.append(
                            f"{where}: {col_field} must be a non-empty column "
                            "name or None"
                        )
                elif not isinstance(val, str):
                    issues.append(
                        f"{where}: {col_field} must be a non-empty column name"
                    )
                else:
                    _check_column(cols, val, where, issues)

            _check_style_names(layer, where, issues)
            _check_numbers(cols, layer, panel, where, issues)
            _check_hue_order(source_columns, layer, where, issues)
            if layer.type in {"contour", "contourf"} and not uses_grid(layer):
                _check_levels(layer, where, issues)
            if layer.type in _VALUE_LABEL_TYPES:
                _check_value_labels(layer, panel, where, issues)
            elif layer.label_at is not None and layer.type in LABEL_PLACES:
                places = LABEL_PLACES[layer.type]
                if layer.label_at not in places:
                    issues.append(f"{where}: label_at must be one of {places}")
                if not layer.label:
                    issues.append(f"{where}: label_at needs a label")
            if layer.type == "stem":
                _check_stem_data(
                    cols, layer, panel, where, issues, allow_empty=owned_empty_scope
                )
            elif layer.type == "stairs":
                if scoped_stairs:
                    _check_discrete_options(layer, where, issues)
                    try:
                        ids = (
                            panel_rows(source_columns, panel)
                            if not filter_problems and (panel.filters or panel.dropna)
                            else range(len(next(iter(cols.values()), ())))
                        )
                        _, _, groups = plan_stairs(cols, layer, panel, ids)
                    except ValueError as error:
                        issues.append(f"{where}: {error}")
                    else:
                        if coordinate_views is not None and any(
                            windows for _, windows in groups
                        ):
                            for axis in ("x", layer.axis):
                                coordinate_views[pi].setdefault(axis, set()).add(())
                else:
                    _check_stairs_data(cols, layer, panel, where, issues)
            elif layer.type in LANE_TYPES:
                if (
                    layer.type == "eventplot"
                    and layer.semantics is None
                    and (
                        layer.colorbar
                        or layer.clabel is not None
                        or layer.cmap_kind != "sequential"
                    )
                ):
                    issues.append(
                        f"{where}: eventplot colour mapping requires semantic "
                        "numeric hue"
                    )
                if scoped_lanes:
                    _check_discrete_options(layer, where, issues)
                    try:
                        plan = plan_lanes(cols, layer, panel)
                    except ValueError as error:
                        issues.append(f"{where}: {error}")
                    else:
                        if coordinate_views is not None and plan.members:
                            for axis in ("x", layer.axis):
                                coordinate_views[pi].setdefault(axis, set()).add(())
                elif layer.type == "eventplot":
                    _check_eventplot_data(cols, layer, panel, where, issues)
                else:
                    _check_interval_data(cols, layer, panel, where, issues)
            elif layer.type == "rug":
                _check_rug_layer(cols, layer, panel, where, issues)

            if scoped_grid:
                _check_discrete_options(layer, where, issues)
                try:
                    grid_budget.admit_grid(
                        prepare_grid(spec.data.matrices, layer, panel)
                    )
                except ValueError as error:
                    issues.append(f"{where}: {error}")
            if scoped_tri:
                _check_discrete_options(layer, where, issues)
                try:
                    admit_triangles(grid_budget, cols, layer, panel)
                except ValueError as error:
                    issues.append(f"{where}: {error}")
            if scoped_vector:
                _check_discrete_options(layer, where, issues)
                try:
                    ids = (
                        panel_rows(source_columns, panel)
                        if not filter_problems and (panel.filters or panel.dropna)
                        else None
                    )
                    admit_vector(grid_budget, spec, layer, panel, source_columns, ids)
                except ValueError as error:
                    issues.append(f"{where}: {error}")
            if scoped_spatial:
                _check_discrete_options(layer, where, issues)
                try:
                    admit_spatial(grid_budget, spec, panel, layer)
                except ValueError as error:
                    issues.append(f"{where}: {error}")
            if (
                not scoped_grid
                and layer.type in _MATRIX_LAYER_TYPES
                and layer.matrix not in spec.data.matrices
            ):
                issues.append(
                    f"{where}: matrix {layer.matrix!r} not found in data "
                    f"(available: {sorted(spec.data.matrices)})"
                )
            if (
                layer.type in _MATRIX_LAYER_TYPES
                and not scoped_grid
                and layer.type != "clustermap"
                and layer.scalar_display is None
                and layer.matrix in nullable_matrices
            ):
                issues.append(
                    f"{where}: null matrix cells require "
                    "a clustermap with complete_features"
                )

            if layer.type == "clustermap":
                issues.extend(
                    f"{where}: {problem}"
                    for problem in cluster_issues(
                        spec.data.matrices.get(layer.matrix)
                        if layer.matrix is not None
                        else None,
                        layer,
                        panel,
                        spec,
                    )
                )
            if layer.type == "heatmap":
                issues.extend(
                    f"{where}: {problem}"
                    for problem in heatmap_issues(
                        spec.data.matrices.get(layer.matrix)
                        if layer.matrix is not None
                        else None,
                        layer,
                        panel,
                        nullable=layer.scalar_display is not None,
                    )
                )
            if (
                layer.type in ROLE_LAYER_TYPES
                and layer.type != "regplot"
                and layer.semantics is not None
            ):
                issues.extend(
                    f"{where}: {issue}"
                    for issue in semantic_data_issues(
                        cols, layer, panel, allow_empty=owned_empty_scope
                    )
                )
            if layer.type in {"scatter", "stripplot"} and layer.semantics is None:
                if layer.edge_color is not None and not _color(layer.edge_color):
                    issues.append(
                        f"{where}: scatter edge_color must be a bounded color"
                    )
                if layer.line_width is not None and (
                    not _finite(layer.line_width) or not 0 <= layer.line_width <= 1000
                ):
                    issues.append(
                        f"{where}: scatter outline line_width must be in [0,1000]"
                    )
            if (
                layer.type in {"line", "lineplot", "stripplot", "ecdf"}
                and layer.semantics is None
                and (layer.colorbar or layer.clabel is not None)
            ):
                issues.append(f"{where}: colorbar requires semantic numeric hue")

            scale_panel = (
                replace(panel, y=panel.y2)
                if layer.axis == "y2" and panel.y2 is not None
                else panel
            )
            if (
                not scoped_native
                and layer.type in {"bar", "errorbar"} | STAT_LAYER_TYPES
            ):
                _check_uncertainty(
                    cols, layer, where, issues, selection=temporal_selection
                )
            if layer.type in STAT_LAYER_TYPES:
                _check_statistical_layer(
                    cols,
                    layer,
                    where,
                    issues,
                    panel=panel,
                    allow_empty=(
                        bool(panel.filters or panel.dropna)
                        and (
                            new_stat_request(layer, panel)
                            or all(len(values) == 0 for values in cols.values())
                        )
                    )
                    or layer.line is not None
                    or owned_empty_scope,
                )
                _check_statistical_scales(
                    cols, layer, panel, where, issues, allow_empty=owned_empty_scope
                )
                if layer.type == "lineplot":
                    _check_lineplot_layer(cols, layer, where, issues)
            if layer.type in {"line", "lineplot"}:
                issues.extend(
                    f"{where}: {problem}"
                    for problem in line_data_issues(cols, layer, panel)
                )
                if explicit_line_inference(layer):
                    try:
                        known_new_line_work += known_line_work(cols, layer)
                        if known_new_line_work > MAX_LINE_WORK:
                            issues.append(
                                "known NEW line figure work exceeds2000000000 "
                                "before RNG/native"
                            )
                    except (ValueError, TypeError, KeyError) as error:
                        issues.append(f"{where}: {error}")

            if layer.type == "hist":
                _check_histogram_layer(cols, layer, scale_panel, where, issues)

            if field_adapter:
                issues.extend(
                    f"{where}: {problem}"
                    for problem in density_issues(cols, layer, panel)
                )
            if layer.type == "kde" and not field_adapter:
                _check_kde_layer(cols, layer, scale_panel, where, issues)

            if layer.type == "kde2d" and not field_adapter:
                _check_kde2d_layer(cols, layer, panel, where, issues)

            if layer.type == "ecdf":
                ecdf_columns = cols
                if layer.semantics is not None:
                    selected = semantic_rows(cols, layer)
                    ecdf_columns = {
                        name: [values[i] for i in selected]
                        for name, values in cols.items()
                    }
                _check_ecdf_layer(ecdf_columns, layer, scale_panel, where, issues)

            if layer.type == "swarmplot":
                _check_discrete_options(layer, where, issues)
                if layer.semantics is None and (
                    layer.colorbar
                    or layer.clabel is not None
                    or layer.cmap_kind != "sequential"
                ):
                    issues.append(
                        f"{where}: swarm colour mapping requires semantic numeric hue"
                    )
                _check_distribution_layer(
                    cols,
                    layer,
                    where,
                    issues,
                    allow_empty=bool(
                        panel.filters
                        or panel.dropna
                        or (
                            isinstance(layer.x, str)
                            and layer.x in cols
                            and not cols[layer.x]
                        )
                    ),
                )
                issues.extend(
                    f"{where}: {issue}"
                    for issue in swarm_semantic_issues(cols, layer, panel)
                )
                width = 0.8 if layer.width is None else layer.width
                if not _finite(width) or not 0 < width <= 1:
                    issues.append(f"{where}: swarm width must be in (0, 1]")
                if layer.dodge is not None and (
                    not _finite(layer.dodge)
                    or not _finite(width)
                    or not 0 <= layer.dodge <= width
                ):
                    issues.append(f"{where}: swarm dodge must be in [0, width]")
                if layer.warn_thresh is not None and (
                    not _finite(layer.warn_thresh) or not 0 <= layer.warn_thresh <= 1
                ):
                    issues.append(f"{where}: warn_thresh must be a fraction in [0, 1]")
                if layer.marker is not None and (
                    not isinstance(layer.marker, str) or layer.marker not in MARKERS
                ):
                    issues.append(
                        f"{where}: swarm marker must be a named filled marker"
                    )
                for name in ("marker_size", "line_width"):
                    number = getattr(layer, name)
                    if number is not None and (
                        not _finite(number)
                        or not 0 <= number <= 1000
                        or (name == "marker_size" and number == 0)
                    ):
                        issues.append(
                            f"{where}: {name} must be a finite size <=1000 "
                            "(marker_size must be positive)"
                        )
                _check_distribution_scales(cols, layer, scale_panel, where, issues)
                rows = distribution_rows(cols, layer)
                if len(rows) > MAX_SWARM_POINTS:
                    issues.append(
                        f"{where}: swarm supports at most {MAX_SWARM_POINTS} "
                        "usable observations per layer"
                    )

            if layer.type in DISTRIBUTION_TYPES:
                from ._box import advanced_box, box_issues

                extended = advanced_box(layer)
                if (
                    layer.type in {"box", "violin", "boxenplot"}
                    and layer.semantics is None
                    and (
                        layer.colorbar
                        or layer.clabel is not None
                        or layer.cmap_kind != "sequential"
                    )
                ):
                    issues.append(
                        f"{where}: box colour mapping requires semantic numeric hue"
                    )
                _check_distribution_layer(
                    cols,
                    layer,
                    where,
                    issues,
                    allow_empty=advanced_boxen(layer)
                    or (
                        (layer.type == "box" or advanced_violin(layer))
                        and bool(panel.filters or panel.dropna)
                    ),
                )
                _check_distribution_scales(cols, layer, scale_panel, where, issues)
                if extended:
                    issues.extend(
                        f"{where}: {issue}"
                        for issue in box_issues(
                            cols,
                            layer,
                            panel,
                            allow_empty=bool(panel.filters or panel.dropna),
                        )
                    )
                if layer.type in {"box", "boxenplot"}:
                    issues.extend(
                        f"{where}: {issue}" for issue in component_issues(layer)
                    )
                if layer.type == "violin":
                    _check_violin_layer(cols, layer, scale_panel, where, issues)
                if layer.type == "boxenplot":
                    issues.extend(
                        f"{where}: {issue}"
                        for issue in letter_value_option_issues(
                            layer.k_depth,
                            layer.width_method,
                            layer.outlier_prop,
                            layer.trust_alpha,
                        )
                    )
                    if advanced_boxen(layer):
                        issues.extend(
                            f"{where}: {issue}"
                            for issue in boxen_issues(
                                cols,
                                layer,
                                scale_panel,
                                allow_empty=bool(panel.filters or panel.dropna),
                            )
                        )
                    if not advanced_boxen(layer) and layer.marker not in (
                        None,
                        "o",
                        "d",
                        "D",
                        "s",
                        "^",
                        "v",
                        "+",
                        "x",
                        ".",
                        "*",
                    ):
                        issues.append(f"{where}: unsupported boxenplot flier marker")
                    width = 0.8 if layer.width is None else layer.width
                    if not _finite(width) or not 0 < width <= 1:
                        issues.append(f"{where}: boxenplot width must be in (0, 1]")
                    if layer.dodge is not None and (
                        not _finite(layer.dodge)
                        or not _finite(width)
                        or not 0 <= layer.dodge <= width
                    ):
                        issues.append(f"{where}: boxenplot dodge must be in [0, width]")
                    for name in ("marker_size", "line_width"):
                        number = getattr(layer, name)
                        if number is not None and (
                            not _finite(number) or not 0 <= number <= 1000
                        ):
                            issues.append(f"{where}: {name} must be in [0,1000]")

            if layer.type == "quiver" and not scoped_vector:
                if layer.group is not None or layer.hue_order is not None:
                    issues.append(f"{where}: quiver grouping requires VectorSpec")
                u_name, v_name = layer.u, layer.v
                if (
                    layer.x in cols
                    and layer.y in cols
                    and isinstance(u_name, str)
                    and u_name in cols
                    and isinstance(v_name, str)
                    and v_name in cols
                ):
                    values = [
                        *cols[layer.x],
                        *cols[layer.y],
                        *cols[u_name],
                        *cols[v_name],
                    ]
                    if layer.c is not None and layer.c in cols:
                        values.extend(cols[layer.c])
                    if not values:
                        issues.append(f"{where}: quiver requires observations")
                    elif any(not _finite(value) for value in values):
                        issues.append(
                            f"{where}: x/y/u/v/c values must be finite numbers"
                        )
                for name, value in (
                    ("quiver_scale", layer.quiver_scale),
                    ("quiver_width", layer.quiver_width),
                ):
                    if value is not None and (not _finite(value) or value <= 0):
                        issues.append(f"{where}: {name} must be positive or None")
                if layer.colorbar and layer.c is None:
                    issues.append(f"{where}: colorbar requires a c column")

            if layer.type in _BIVARIATE_DENSITY_TYPES and not field_adapter:
                if layer.x in cols and layer.y in cols:
                    values = [*cols[layer.x], *cols[layer.y]]
                    if not values and panel.grid_cohort is not True:
                        issues.append(f"{where}: density plot requires observations")
                    elif any(not _finite(value) for value in values):
                        issues.append(f"{where}: x/y values must be finite numbers")
                if layer.type == "hist2d":
                    if type(layer.density) is not bool:
                        issues.append(f"{where}: density must be true or false")
                    bins = layer.bins
                    valid_bins = type(bins) is int and 1 <= bins <= MAX_BIVARIATE_BINS
                    if isinstance(bins, list):
                        if len(bins) == 2:
                            valid_bins = all(
                                type(value) is int and 1 <= value <= MAX_BIVARIATE_BINS
                                for value in bins
                            )
                        else:
                            valid_bins = (
                                3 <= len(bins) <= MAX_BIVARIATE_BINS + 1
                                and all(_finite(value) for value in bins)
                                and all(
                                    cast(float, a) < cast(float, b)
                                    for a, b in pairwise(bins)
                                )
                            )
                    if not valid_bins:
                        issues.append(
                            f"{where}: bins must be an integer in "
                            f"1..{MAX_BIVARIATE_BINS}, "
                            "an [x, y] integer pair in that range, or "
                            f"3..{MAX_BIVARIATE_BINS + 1} increasing finite edges"
                        )
                else:
                    if (
                        type(layer.gridsize) is not int
                        or not 1 <= layer.gridsize <= MAX_BIVARIATE_BINS
                    ):
                        issues.append(
                            f"{where}: gridsize must be an integer in "
                            f"1..{MAX_BIVARIATE_BINS}"
                        )
                    if layer.mincnt is not None and (
                        type(layer.mincnt) is not int or layer.mincnt < 0
                    ):
                        issues.append(
                            f"{where}: mincnt must be a nonnegative integer or None"
                        )
                    if layer.type == "hexbin" and panel.grid_cohort is True:
                        from ._hex_field import hex_issues

                        issues.extend(
                            f"{where}: {problem}"
                            for problem in hex_issues(layer, panel)
                        )

            if (
                layer.type == "stackplot"
                and layer.x in cols
                and layer.y in cols
                and isinstance(layer.group, str)
                and layer.group in cols
            ):
                _check_stackplot_data(cols, layer, where, issues)

            if layer.type == "stripplot":
                jitter = 0.15 if layer.jitter is None else layer.jitter
                if not _finite(jitter) or not (0 <= jitter <= 0.5):
                    issues.append(f"{where}: jitter must be between 0 and 0.5")
                issues.extend(
                    f"{where}: {issue}" for issue in strip_option_issues(layer)
                )
                if categorical_strip(layer):
                    strip_columns = cols
                    if layer.semantics is not None:
                        selected = semantic_rows(cols, layer)
                        strip_columns = {
                            name: [values[i] for i in selected]
                            for name, values in cols.items()
                        }
                    _check_distribution_layer(
                        strip_columns,
                        layer,
                        where,
                        issues,
                        allow_empty=bool(panel.filters or panel.dropna),
                    )
                    _check_distribution_scales(
                        strip_columns, layer, scale_panel, where, issues
                    )
                    if layer.dodge is not None and (
                        not _finite(layer.dodge) or not 0 <= layer.dodge <= 1
                    ):
                        issues.append(f"{where}: strip dodge must be in [0,1]")
            elif layer.jitter is not None:
                issues.append(f"{where}: jitter only applies to stripplot layers")

            if layer.type == "regplot":
                issues.extend(
                    f"{where}: {problem}"
                    for problem in regression_option_issues(
                        layer.regression, layer.degree, layer.confidence
                    )
                )
                config = layer.regression
                if layer.orient not in ("v", "h"):
                    issues.append(f"{where}: regression orient must be v or h")
                if config is None and layer.orient == "h":
                    issues.append(
                        f"{where}: horizontal regression requires "
                        "explicit RegressionSpec"
                    )
                value_axis = (
                    panel.x
                    if layer.orient == "h"
                    else panel.y2
                    if layer.axis == "y2"
                    else panel.y
                )
                if (
                    config is not None
                    and getattr(config, "residual", False)
                    and (value_axis is not None and value_axis.scale != "linear")
                ):
                    issues.append(f"{where}: residual response axes must be linear")
                if type(layer.degree) is not int or not (1 <= layer.degree <= 10):
                    issues.append(f"{where}: degree must be an integer from 1 to 10")
                if layer.confidence is not None and (
                    not _finite(layer.confidence) or not (0 < layer.confidence < 100)
                ):
                    issues.append(
                        f"{where}: confidence must be between 0 and 100, or None"
                    )
                if (
                    layer.x in cols
                    and layer.y in cols
                    and (layer.group is None or layer.group in cols)
                    and type(layer.degree) is int
                    and 1 <= layer.degree <= 10
                    and order_valid
                ):
                    _check_regression_data(
                        cols,
                        layer,
                        where,
                        issues,
                        panel=panel,
                        source_ids=(
                            None
                            if filter_problems
                            else panel_rows(source_columns, panel)
                        ),
                        allow_empty=bool(
                            panel.filters or panel.dropna or layer.hue_order is not None
                        ),
                    )

            if layer.drawstyle not in _DRAWSTYLES:
                issues.append(
                    f"{where}: invalid drawstyle {layer.drawstyle!r}; "
                    f"valid: {sorted(_DRAWSTYLES)}"
                )
            elif layer.type != "line" and layer.drawstyle != "default":
                issues.append(f"{where}: drawstyle only applies to line layers")

            if layer.axis not in _LAYER_AXES:
                issues.append(f"{where}: invalid axis {layer.axis!r}")
            elif layer.axis == "y2":
                if layer.type not in _AXIS_ROUTABLE_TYPES:
                    issues.append(
                        f"{where}: axis='y2' is not supported for {layer.type!r} "
                        f"layers (only {sorted(_AXIS_ROUTABLE_TYPES)} route to "
                        "the secondary axis)"
                    )
                elif layer.type == "hist" and layer.orient != "v":
                    issues.append(
                        f"{where}: horizontal distributions do not route to y2; "
                        "their mass axis would share primary x"
                    )
                elif panel.y2 is None:
                    issues.append(
                        f"{where}: routes to y2 but panel {pi} has no secondary "
                        "axis (use .secondary_yaxis(...))"
                    )

            uses_cmap = (
                scoped_grid
                or scoped_tri
                or layer.type in {"contour3d", "contourf3d"} | _CMAP_LAYER_TYPES
                or (
                    layer.type in {"scatter", "scatter3d", "quiver"}
                    and layer.c is not None
                )
            )
            if uses_cmap and layer.cmap_kind not in _CMAP_KINDS:
                issues.append(f"{where}: invalid cmap_kind {layer.cmap_kind!r}")

            if layer.type in _POINT_TYPES:
                _check_point(layer, "at", where, issues)
                _check_point(layer, "to", where, issues)

            if not _finite(layer.alpha) or not (0.0 <= layer.alpha <= 1.0):
                issues.append(f"{where}: alpha {layer.alpha!r} must be in [0, 1]")

    for (pi, li), bar_rows, domain in bar_domains(spec, pending_bars):
        try:
            position(bar_rows, domain, spec, pi, li, pending_bars)
        except (ValueError, TypeError, KeyError, OverflowError) as error:
            kind = spec.panels[pi].layers[li].type
            issues.append(f"panel {pi} layer {li} ({kind}): {error}")

    try:
        scalar_plans(spec, grid_budget)
    except ValueError as error:
        issues.append(str(error))

    _check_shared_category_scales(spec, colsn, issues)
    if coordinate_views is not None:
        issues.extend(transform_sharing_issues(spec, coordinate_views))
    issues.extend(shared_scale_issues(spec))
    if any(
        layer.pack_scope is not None for panel in spec.panels for layer in panel.layers
    ):
        from ._semantics import shared_scale_domains
        from ._swarm_scope import scope_plans

        domains = shared_scale_domains(spec)
        for pi, panel in enumerate(spec.panels):
            if not panel_filter_issues(source_columns, panel):
                _, problems = scope_plans(
                    panel_columns(source_columns, panel), panel, domains=domains
                )
                issues.extend(f"panel {pi}: {problem}" for problem in problems)
    if spec.facet_template is not None:
        from ._facet import facet_template_issues

        issues.extend(facet_template_issues(spec))
    if not issues and (
        spec.panel_layout is not None
        or any(panel.panel_id is not None for panel in spec.panels)
    ):
        from ._layout import sharing_role_issues

        issues.extend(sharing_role_issues(spec))
    return issues


class InvalidSpecError(ValueError):
    """A figure that fails validation; ``issues`` holds each finding."""

    def __init__(self, issues: list[str]):
        self.issues = issues
        super().__init__("invalid FigureSpec:\n  - " + "\n  - ".join(issues))


def assert_valid(spec: FigureSpec) -> None:
    """Raise ``InvalidSpecError`` (a ``ValueError``) with all issues, if any."""
    issues = validate(spec)
    if issues:
        raise InvalidSpecError(issues)
