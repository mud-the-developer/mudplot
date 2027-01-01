"""Real Matplotlib artists for finite planar geometry; no statistical effects."""

from itertools import pairwise

from ._components import apply_component_style
from ._native_geometry import SEGMENTS, SPANS
from ._series_style import layer_cue, take_color
from .theme import _error_strokes


def apply_scatter_style(artist, style):
    if style.color is not None or style.face_color is not None:
        artist.set_facecolors(style.face_color or style.color)
    if style.edge_color is not None:
        artist.set_edgecolors(style.edge_color)
    if style.marker_size is not None:
        artist.set_sizes([style.marker_size**2])
    if style.line_width is not None:
        artist.set_linewidth(style.line_width)
    if style.line_style is not None:
        artist.set_linestyle(
            "solid" if style.line_style == "none" else style.line_style
        )
        if style.line_style == "none":
            artist.set_linewidth(0)
    if style.alpha is not None:
        artist.set_alpha(style.alpha)


def _label_error_points(ax, layer, xs, ys, errors) -> None:
    from ._value_labels import label_points, label_size, texts

    below, above = ([0.0] * len(ys),) * 2 if errors is None else errors
    label_points(
        ax,
        texts(layer, ys),
        xs,
        ys,
        [y - e for y, e in zip(ys, below, strict=True)],
        [y + e for y, e in zip(ys, above, strict=True)],
        radius=(4 if layer.marker_size is None else layer.marker_size) / 2,
        size=label_size(),
    )


def draw_geometry(ax, layer, prepared, colors, index, theme, layer_slot):
    import numpy as np

    from ._native_annotations import apply_path_effects, draw_literal
    from ._native_geometry import LITERALS
    from ._render import _LINT_TRACE, _decorate, _decorate_series_label

    kind = layer.type
    style = layer.native_style
    if kind in LITERALS:
        draw_literal(ax, layer, prepared, colors, index)
        return
    if kind in {"bar", "barh"}:
        from ._native_bars import draw_bars

        draw_bars(ax, layer, prepared, colors, theme, layer_slot)
        return
    if kind == "pie":
        from ._native_bars import draw_pie

        draw_pie(ax, layer, prepared, colors)
        return
    if kind in SEGMENTS:
        draw = ax.hlines if kind == "hlines" else ax.vlines
        ink = take_color(colors, layer)
        artist = draw(
            *prepared,
            colors=ink,
            linewidths=layer.line_width,
            linestyles=layer.line_style or "solid",
            alpha=layer.alpha,
            label=_decorate(layer.label, layer.citation, layer.href),
        )
        apply_component_style(artist, style)
        apply_path_effects(artist, layer.path_effects)
        return
    if kind in SPANS:
        draw = ax.axhspan if kind == "hspan" else ax.axvspan
        artist = draw(
            *prepared,
            color=take_color(colors, layer),
            alpha=layer.alpha,
            label=_decorate(layer.label, layer.citation, layer.href),
        )
        apply_component_style(artist, style, body=True)
        apply_path_effects(artist, layer.path_effects, body=True)
        return
    if layer.interval is not None:
        from ._interval import draw_intervals

        draw_intervals(ax, layer, prepared, colors, theme, layer_slot)
        return
    trace = _LINT_TRACE.get()
    for key, xs, ys, errors in prepared if kind == "errorbar" else ():
        ink = take_color(colors, layer, key)
        if not xs:
            continue
        marker = (
            (style.marker if style else None)
            or layer.marker
            or layer_cue(theme, "markers", layer, key, 0, cycle=False)
            or "o"
        )
        points = (
            {"fmt": marker}
            if layer.line_style is None
            else {"fmt": "", "marker": marker, "linestyle": layer.line_style}
        )
        error_width, cap_width = _error_strokes(layer, theme)
        # Line and error ranges have separate existing stroke owners.
        container = ax.errorbar(
            xs,
            ys,
            xerr=errors[0],
            yerr=errors[1],
            **points,
            label=_decorate_series_label(layer, key),
            color=ink,
            alpha=layer.alpha,
            markersize=4 if layer.marker_size is None else layer.marker_size,
            linewidth=layer.line_width,
            ecolor=layer.error_color,
            elinewidth=error_width,
            capsize=2 if layer.capsize is None else layer.capsize,
            capthick=cap_width,
        )
        if trace is not None:
            trace.mark(key, container, layer.group is not None)
        point = container.lines[0]
        if point is not None:
            apply_component_style(point, style)
        if layer.value_labels:
            _label_error_points(ax, layer, xs, ys, errors[1])
    if kind == "band":
        draw = ax.fill_betweenx if layer.orient == "h" else ax.fill_between
        cfg = layer.fill
        for key, series, where in prepared:
            ink = take_color(colors, layer, key)
            if not any(a and b for a, b in pairwise(where)):
                continue
            native = [np.asarray(values, dtype=float) for values in series]
            artist = draw(
                *native,
                where=where,
                step=None if cfg is None else cfg.step,
                interpolate=False if cfg is None else cfg.interpolate,
                label=_decorate_series_label(layer, key),
                color=ink,
                alpha=layer.alpha if layer.alpha < 1 else 0.25,
                linewidth=layer.line_width if layer.line_width is not None else 0.0,
            )
            if trace is not None:
                trace.mark(key, artist, layer.group is not None)
            apply_component_style(artist, style, body=True)
            apply_path_effects(artist, layer.path_effects, body=True)
