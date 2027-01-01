"""Publishable font embedding, and math glyphs that match the text."""

import re
from typing import Any, cast

import matplotlib.pyplot as plt
import mudplot as mp
import pytest
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.t2CharStringPen import T2CharStringPen
from matplotlib import font_manager
from mudplot import _fonts

FAMILY = "Mudplot Test Outlines"


@pytest.fixture
def postscript_face(tmp_path):
    """A minimal installed font with PostScript (CFF) outlines."""
    characters = {code: f"g{code}" for code in range(33, 127)}
    glyphs = [".notdef", "space", *characters.values()]
    pen = T2CharStringPen(600, None)
    for index, point in enumerate(((50, 0), (550, 0), (550, 700), (50, 700))):
        (pen.lineTo if index else pen.moveTo)(point)
    pen.closePath()
    box = pen.getCharString()
    names = {"familyName": FAMILY, "styleName": "Regular"}
    builder = FontBuilder(1000, isTTF=False)
    builder.setupGlyphOrder(glyphs)
    builder.setupCharacterMap({32: "space", **characters})
    builder.setupCFF(
        "MudplotTest", {"FullName": FAMILY}, dict.fromkeys(glyphs, box), {}
    )
    builder.setupHorizontalMetrics(dict.fromkeys(glyphs, (600, 50)))
    builder.setupHorizontalHeader(ascent=800, descent=-200)
    builder.setupNameTable({**names, "psName": "MudplotTest"})
    builder.setupOS2(sTypoAscender=800, usWinAscent=800, usWinDescent=200)
    builder.setupPost()
    path = tmp_path / "MudplotTest.otf"
    builder.save(path)
    known = list(font_manager.fontManager.ttflist)
    font_manager.fontManager.addfont(path)
    yield FAMILY
    font_manager.fontManager.ttflist[:] = known
    cast(Any, font_manager.fontManager)._findfont_cached.cache_clear()


def _plot():
    plot = mp.plot({"x": [1, 2, 3], "y": [1, 2, 4]}).line("x", "y")
    return plot.labels(x=r"Delay $p_{95}$ ($\mu$s)", y="Rate (Mbit/s)").size(3.5, 2.6)


@pytest.mark.parametrize("journal", [None, "ieee", "nature"])
def test_pdf_and_eps_embed_truetype_fonts(tmp_path, journal):
    plot = _plot()
    if journal:
        plot.journal(journal)
    plot.save(tmp_path / "a.pdf")
    data = (tmp_path / "a.pdf").read_bytes()
    assert b"/FontFile2" in data and b"/CIDFontType2" in data
    assert b"/Type3" not in data
    # A character map keeps the text selectable and searchable.
    assert data.count(b"/ToUnicode") >= data.count(b"/CIDFontType2")
    plot.save(tmp_path / "b.pdf")
    assert (tmp_path / "b.pdf").read_bytes() == data
    plot.save(tmp_path / "a.eps")
    kinds = re.findall(r"/FontType (\d+)", (tmp_path / "a.eps").read_text("latin-1"))
    # Matplotlib 3.8 adds a Type 3 twin for interpreters that lack Type 42.
    assert "42" in kinds


def test_postscript_outlines_keep_a_valid_file_and_are_reported(
    tmp_path, postscript_face
):
    plot = _plot().font(family=postscript_face)
    figure = plot.render()
    try:
        assert _fonts.type3_faces(figure) == [FAMILY]
    finally:
        plt.close(figure)
    plot.save(tmp_path / "a.pdf")
    data = (tmp_path / "a.pdf").read_bytes()
    assert b"/Type3" in data and b"/FontFile2" not in data
    plot.save(tmp_path / "a.eps")
    assert "/FontType 42" not in (tmp_path / "a.eps").read_text("latin-1")


def test_an_unused_fallback_face_does_not_force_type_3(postscript_face):
    with plt.rc_context({"font.family": ["DejaVu Sans", postscript_face]}):
        figure = plt.figure()
        figure.text(0.1, 0.5, "Rate")
        assert _fonts.type3_faces(figure) == []
        figure.text(0.1, 0.2, "hidden", fontfamily=postscript_face, visible=False)
        assert _fonts.type3_faces(figure) == []
    plt.close(figure)


def _math_faces(figure):
    figure.canvas.draw()
    return {face.family_name for face in _fonts._drawn_faces(figure)}


def test_math_matches_a_times_like_face():
    with plt.rc_context({"font.family": ["STIXGeneral"]}):
        assert _fonts.math_rc() == {"mathtext.fontset": "stix"}
    figure = _plot().font(family="STIXGeneral").render()
    try:
        assert {face[:4] for face in _math_faces(figure)} == {"STIX"}
    finally:
        plt.close(figure)


@pytest.fixture
def sans_family():
    """An installed sans face with italic and bold faces."""
    for family in ("Liberation Sans", "Arial", "Helvetica", "FreeSans"):
        if _fonts._has_styles(family):
            return family
    pytest.skip("no Helvetica-like family is installed")


def test_math_in_a_sans_figure_uses_the_text_face_in_every_draw(tmp_path, sans_family):
    plot = _plot().font(family=sans_family).labels(title=r"$\mathbf{46}$ of $x_i$")
    figure = plot.render()
    try:
        assert _math_faces(figure) == {sans_family}
        # The theme's settings are gone here, and a redraw still keeps the face.
        before = bytes(figure.canvas.buffer_rgba())
        figure.canvas.draw()
        assert bytes(figure.canvas.buffer_rgba()) == before
    finally:
        plt.close(figure)
    plot.save(tmp_path / "a.pdf")
    data = (tmp_path / "a.pdf").read_bytes()
    assert b"DejaVu" not in data and b"/Type3" not in data


def test_math_of_the_dejavu_faces_stays_in_their_family():
    figure = _plot().render()
    try:
        assert _math_faces(figure) == {"DejaVu Sans"}
    finally:
        plt.close(figure)
    with plt.rc_context({"font.family": ["DejaVu Serif"]}):
        assert _fonts.math_rc() == {"mathtext.fontset": "dejavuserif"}


def test_math_choice_ignores_missing_fonts_without_a_warning(caplog):
    with plt.rc_context({"font.family": ["No Such Face", "STIXGeneral"]}):
        assert _fonts.math_rc() == {"mathtext.fontset": "stix"}
    with plt.rc_context({"font.family": ["No Such Face"]}):
        assert _fonts.math_rc() == {}
    with plt.rc_context({"font.family": ["STIXGeneral"], "text.usetex": True}):
        assert _fonts.math_rc() == {}
    assert not caplog.records


def test_postscript_outlines_are_never_embedded_as_type_42(monkeypatch):
    from mudplot import _fonts

    monkeypatch.setattr(_fonts, "type3_faces", lambda figure: ["Some CFF Face"])
    with plt.rc_context({"pdf.fonttype": 42, "ps.fonttype": 42}):
        assert _fonts.embed_rc(plt.figure()) == {"pdf.fonttype": 3, "ps.fonttype": 3}
