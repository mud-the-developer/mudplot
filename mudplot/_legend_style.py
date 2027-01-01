"""Finite native legend styles on existing artist handles only."""

HANDLERS = ("line-pair", "scatter-pair")
FIGURE_LOCATIONS = ("outside top", "outside bottom", "outside right")
TAG_STYLES = ("a)", "(a)", "a", "(A)", "A")
TAG_POSITIONS = ("above", "below", "xlabel")


def legend_style_issues(config):
    issues = []
    if config.ncols is not None and (
        type(config.ncols) is not int or not 1 <= config.ncols <= 8
    ):
        issues.append("legend ncols must be an integer within 1..8")
    if config.handler is not None and config.handler not in HANDLERS:
        issues.append("legend handler must be line-pair or scatter-pair")
    return issues


def figure_issues(spec):
    """Problems of the one legend and the tags that belong to the whole figure."""
    from ._ecdf import finite_number
    from .spec import LegendSpec, PanelTagSpec

    issues = []
    legend = spec.shared_legend
    if legend is not None:
        if not isinstance(legend, LegendSpec):
            return ["shared_legend must be a LegendSpec"]
        if legend.location not in FIGURE_LOCATIONS:
            issues.append(
                f"shared_legend location must be one of {', '.join(FIGURE_LOCATIONS)}"
            )
        anchor = legend.bbox_to_anchor
        if anchor is not None and (
            not isinstance(anchor, (list, tuple))
            or len(anchor) != 2
            or not all(finite_number(value) for value in anchor)
        ):
            issues.append("shared_legend bbox_to_anchor needs two finite fractions")
        issues.extend(f"shared_legend: {item}" for item in legend_style_issues(legend))
    tags = spec.panel_tags
    if tags is not None:
        if not isinstance(tags, PanelTagSpec):
            issues.append("panel_tags must be a PanelTagSpec")
        else:
            if tags.style not in TAG_STYLES:
                issues.append(f"panel_tags style must be one of {TAG_STYLES}")
            if tags.position not in TAG_POSITIONS:
                issues.append(f"panel_tags position must be one of {TAG_POSITIONS}")
            if type(tags.bold) is not bool:
                issues.append("panel_tags bold must be true or false")
    return issues


def legend_handlers(handles, config, existing=None):
    """Opt in per real matching handle; preserve other native/custom owners."""
    handlers = {} if existing is None else existing
    if config.handler is None:
        return handlers
    from matplotlib.collections import PathCollection
    from matplotlib.legend_handler import HandlerLine2D, HandlerPathCollection
    from matplotlib.lines import Line2D

    if config.handler == "line-pair":
        artist_type, handler = Line2D, HandlerLine2D(numpoints=2)
    else:
        # Native y-offset defaults follow legend.scatterpoints (one); supply
        # two offsets so the provider retains both authored handler positions.
        artist_type, handler = (
            PathCollection,
            HandlerPathCollection(numpoints=2, yoffsets=[0.375, 0.375]),
        )
    return {
        **handlers,
        **{artist: handler for artist in handles if isinstance(artist, artist_type)},
    }
