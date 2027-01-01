"""Colour, marker, line-style and hatch spellings Matplotlib can draw.

Validation must refuse what the renderer would refuse, without importing it. The
tables follow Matplotlib's documented names; ``tests/test_style_names.py`` checks
them against the installed version.
"""

from __future__ import annotations

import re

_CSS = """
aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue
blueviolet brown burlywood cadetblue chartreuse chocolate coral cornflowerblue
cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey
darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon
darkseagreen darkslateblue darkslategray darkslategrey darkturquoise darkviolet
deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen
fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew
hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon
lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen lightgrey
lightpink lightsalmon lightseagreen lightskyblue lightslategray lightslategrey
lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine
mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue
mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose
moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid
palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink
plum powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon
sandybrown seagreen seashell sienna silver skyblue slateblue slategray slategrey
snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white
whitesmoke yellow yellowgreen none tab:blue tab:brown tab:cyan tab:gray tab:green
tab:grey tab:olive tab:orange tab:pink tab:purple tab:red
"""
_COLORS = frozenset(_CSS.split())
_HEX = re.compile(r"#(?:[0-9a-fA-F]{3}|[0-9a-fA-F]{4}|[0-9a-fA-F]{6}|[0-9a-fA-F]{8})")
_MARKERS = frozenset([*".,ov^<>12348sp*hH+xDd|_PX", "", " ", "None", "none"])
_LINE_STYLES = frozenset(
    {"-", "--", "-.", ":", "solid", "dashed", "dashdot", "dotted"}
    | {"", " ", "None", "none"}
)


def is_color(value) -> bool:
    if not isinstance(value, str):
        return False
    if value in "bcgkmrwy" and len(value) == 1:
        return True
    if value.lower() in _COLORS or _HEX.fullmatch(value):
        return True
    if re.fullmatch(r"C[0-9]+", value) or value.lower().startswith("xkcd:"):
        return True
    try:  # a grey level written as text
        return 0 <= float(value) <= 1
    except ValueError:
        return False


def is_marker(value) -> bool:
    return isinstance(value, str) and (
        value in _MARKERS or (len(value) > 2 and value[0] == value[-1] == "$")
    )


def is_line_style(value) -> bool:
    return isinstance(value, str) and value in _LINE_STYLES


def is_hatch(value) -> bool:
    return isinstance(value, str) and set(value) <= set("/\\|-+xXoO.*")
