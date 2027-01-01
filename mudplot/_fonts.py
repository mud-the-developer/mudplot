"""Font choices that follow from the text family: math glyphs and embedding."""

from __future__ import annotations

import re
from functools import lru_cache


def math_rc() -> dict:
    """rcParams that draw ``$math$`` in a face matching the text face.

    Reads the active rcParams, after a journal has pinned its available faces.
    Matplotlib looks them up when it draws, see ``_figure.SpecFigure``.
    """
    import matplotlib as mpl

    from ._render import _FMT

    # TeX sets its own math; another fontset would only move what it lays out.
    if mpl.rcParams["text.usetex"] or _FMT.get() == "pgf":
        return {}
    face = _text_face()
    if face is None or face.startswith("DejaVu Sans"):
        return {}
    if face.startswith("DejaVu Serif"):
        return {"mathtext.fontset": "dejavuserif"}
    if _is_serif(face):
        return {"mathtext.fontset": "stix"}
    if not _has_styles(face):
        return {"mathtext.fontset": "stixsans"}
    # No math face looks like Helvetica, so letters and digits come from the text
    # face itself; symbols it lacks come from STIX.
    name = re.sub(r"([\\:\-,])", r"\\\1", face)
    return {
        "mathtext.fontset": "custom",
        "mathtext.fallback": "stixsans",
        "mathtext.rm": name,
        "mathtext.sf": name,
        "mathtext.it": f"{name}:italic",
        "mathtext.bf": f"{name}:bold",
        "mathtext.bfit": f"{name}:italic:bold",
        "mathtext.cal": "cmsy10",
    }


def _has_styles(face: str) -> bool:
    """Whether a family has the italic and bold faces that math needs."""
    from matplotlib import font_manager

    faces = [font for font in font_manager.fontManager.ttflist if font.name == face]
    return any(font.style in ("italic", "oblique") for font in faces) and any(
        isinstance(font.weight, int) and font.weight >= 600 for font in faces
    )


def _text_face() -> str | None:
    """Name of the installed face that ordinary text starts with, if any."""
    import matplotlib as mpl
    from matplotlib import font_manager

    for family in mpl.rcParams["font.family"]:
        props = font_manager.FontProperties(family=[family])
        try:
            path = font_manager.findfont(props, fallback_to_default=False)
        except ValueError:
            continue
        return font_manager.get_font(path).family_name
    return None


def _is_serif(face: str) -> bool:
    import matplotlib as mpl

    if face in mpl.rcParams["font.serif"]:
        return True
    if face in mpl.rcParams["font.sans-serif"]:
        return False
    return _has_serifs(face)


@lru_cache
def _has_serifs(face: str) -> bool:
    """Whether the font file classifies its own design as a serif face."""
    from matplotlib import font_manager

    path = font_manager.findfont(font_manager.FontProperties(family=[face]))
    table = font_manager.get_font(path).get_sfnt_table("OS/2")
    if table is not None:
        # PANOSE: 2 is Latin text, whose serif styles 2-10 have serifs.
        kind, style = table["panose"][:2]
        if kind == 2 and style > 1:
            return style <= 10
        # Otherwise the IBM class in the high byte: 1-5 and 7 have serifs.
        family_class = table["sFamilyClass"] >> 8
        if family_class:
            return family_class in {1, 2, 3, 4, 5, 7}
    name = face.lower()
    return "sans" not in name and any(
        word in name for word in ("serif", "roman", "times", "stix", "libertin")
    )


def embed_rc(fig) -> dict:
    """rcParams for embedding the figure's fonts in a PDF or PostScript file.

    Publishers reject Type 3 fonts, but Matplotlib writes a broken file when a
    face with PostScript outlines is embedded as Type 42, and the type is set
    per file. One such face therefore decides for all, also against the caller's rc.
    """
    kind = 3 if type3_faces(fig) else 42
    return {"pdf.fonttype": kind, "ps.fonttype": kind}


def type3_faces(fig) -> list[str]:
    """Names of the drawn faces that force Type 3 fonts into a PDF or EPS file."""
    return sorted(
        {face.family_name for face in _drawn_faces(fig) if _postscript_outlines(face)}
    )


def _drawn_faces(fig) -> list:
    """The font of every glyph the figure draws, fallback and math faces included."""
    import matplotlib as mpl

    with mpl.rc_context(getattr(fig, "draw_rc", {})):
        return _faces(fig)


def _faces(fig) -> list:
    from matplotlib import font_manager
    from matplotlib.mathtext import MathTextParser
    from matplotlib.text import Text

    faces = {}
    plain = {}
    for text in fig.findobj(Text):
        if not text.get_visible() or not text.get_text() or text.get_usetex():
            continue
        props = text.get_fontproperties()
        label, math = text._preprocess_math(text.get_text())
        if math:
            for line in label.split("\n"):
                for glyph in MathTextParser("path").parse(line, 72, props).glyphs:
                    faces[str(glyph[0].fname)] = glyph[0]
        else:
            plain.setdefault(props, set()).update(label)
    for props, characters in plain.items():
        paths = font_manager.fontManager._find_fonts_by_props(props)
        fonts = [font_manager.get_font(path) for path in paths]
        for character in characters - {"\n"}:
            # The first family with the glyph draws it; otherwise the first family.
            face = next(
                (font for font in fonts if font.get_char_index(ord(character))),
                fonts[0],
            )
            faces[str(face.fname)] = face
    return list(faces.values())


def _postscript_outlines(face) -> bool:
    return _is_cff(str(face.fname), getattr(face, "face_index", 0))


@lru_cache
def _is_cff(path: str, index: int) -> bool:
    from fontTools.ttLib import TTFont

    with TTFont(path, fontNumber=index, lazy=True) as font:
        return font.sfntVersion == "OTTO"
