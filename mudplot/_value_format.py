"""Number formats of value labels: a short grammar instead of Python's whole one.

``[+][,][.0-.6](f|%|e|g)`` and at most eight literal characters behind it, such as
``.1f``, ``+.2f``, ``,.0f``, ``.1%``, ``.1f%`` or ``.0f ms``.
"""

from __future__ import annotations

import re
from decimal import Decimal

GRAMMAR = "[+][,][.0-.6](f|%|e|g) plus up to 8 literal characters, e.g. '.1f%'"
_FORMAT = re.compile(r"(\+?,?)((?:\.[0-6])?)([f%eg])([^\x00-\x1f]{0,8})")
MINUS = "\N{MINUS SIGN}"


def valid_value_format(text) -> bool:
    # "%.1f" would read as an exact percentage followed by the letters ".1f".
    return (
        isinstance(text, str)
        and _FORMAT.fullmatch(text) is not None
        and not (text[0] == "%" and len(text) > 1)
    )


def format_value(value, text: str, *, minus: str = MINUS) -> str:
    """Write one finite number; integers keep every digit."""
    match = _FORMAT.fullmatch(text)
    if match is None:
        raise ValueError(f"value label format must be {GRAMMAR}")
    flags, precision, kind, suffix = match.groups()
    if type(value) is int:
        # float() would round large identifiers and counts.
        number = (
            format(value, flags + "d")
            if kind == "g"
            else format(Decimal(value), flags + precision + kind)
        )
    else:
        number = format(value, flags + precision + kind)
    return number.replace("-", minus) + suffix
