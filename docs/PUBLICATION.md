# Publication figures

Prepare physical size and figure references, then check the output at its actual publication size. For opt-in composition, see [scientific composition and QA](SCIENTIFIC_QUALITY.md).

## Paper styles

In v4, try `.style("classic")` for an open serif plot or `.style("technical")`
for a boxed plot. These are **frame choices**, not journal requirements. In
either editor choose **Paper style → Apply style**. Undo restores the previous
frame in one step. Choosing a style is optional.

```python
import mudplot as mp

p = (mp.plot({"load": [10, 30, 50], "delay": [4, 6, 11]})
     .line("load", "delay", marker="o").labels(x="Load (%)", y="Delay (ms)")
     .tex_size("ieee", columns=1).style("classic").palette(profile="contrast"))
```

The style replaces the font family, frame, grid and tick appearance. It keeps
font sizes, tick positions, units, dimensions, colours, marks and captions as
authored. Use `.tex_size()` first for its dimensions and type sizes, last for
its typeface too. An active `.journal()` overrides fonts and axis width at
render time. With native text, redraws and exports keep the installed journal
fonts chosen for that figure. To use your own font instead, clear the journal
with `.journal(None)` before setting the font.
`.theme("minimal")` resets the **whole theme**, including the
palette; `.style("minimal")` does not. A layer's `style=` maps a column to
marks. Saved figures contain ordinary 0.1 settings, not a style name.

**Choose line weights independently.** Try `.style("technical").stroke("bold")`
for a sparse chart, `regular` for general use or `fine` when marks are close.
Use `create --stroke bold`, the **Stroke weight** control in either editor or
`{"type":"SetStroke","name":"bold"}`. Check the actual size: thick caps can
hide short intervals. The [weight table](REFERENCE.md#stroke-weights) lists
data lines (including stems and other lines using the default), error bars
and caps, bar and legend edges, axes, ticks, hatches and grid lines in points.
Widths do not turn hidden marks or grid lines on. Explicit layer widths,
including zero, and data-mapped widths take priority. Both `.style()` and
`.stroke()` apply the selected frame widths; make manual axis edits after
them. Journals can override axis width. Undo the edit or use `.theme()` to
reset the entire theme. No choice keeps the original widths, not `regular`.
Only files with a selection include `theme.stroke`; older strict readers
that do not know this field reject them.

### Balanced

Try `plot.save("plot.pdf", layout_policy="balanced")` or
`mudplot render plot.mplot.json plot.pdf --layout-policy balanced`. This option
measures the usable panel after labels and legends, in points, not pixels. Open
space allows stronger lines and larger symbols. Close pairs, small gaps between
bars and short intervals limit the change. The policy never makes the page
taller, moves a measurement, changes a colour or adds markers to plain lines.

Use it for ordinary 2D lines, scatter, bars (including horizontal), error bars
and reference lines. Specialized plots, mapped roles and nested layouts keep
their original rendering. Leave the sizes you want fitted unset. Explicit
layer sizes and stroke presets take priority. Standard axes, ticks and type can
grow when there is room. A legend that covers data moves above the axes.

The option changes one output, not the file. To keep it with the figure, store
it: `plot.layout_policy("balanced")`, `create --layout-policy balanced` or the
**Sizing policy** form in either editor. Every later render, check, bundle and
preview then uses it, unless another policy or `off` is asked for. Files with a
stored policy need v4.1.

Run `mudplot lint plot.mplot.json --layout-policy balanced --json` to see the
chosen targets or the reason for keeping the original in `measurements.repairs`.
Check the actual output: even the smallest readable mark can cover a very close
pair. Increase the available height or split a crowded view rather than moving
points. [How sizing works](SCIENTIFIC_QUALITY.md#balanced).

### Style gallery

For communications curves, start with `technical` and the `contrast` palette.
Try `classic` for an open frame, `modern` for comparing heights across groups,
`minimal` for small multiples and `editorial` for magazine figures. These are
starting points, not venue rules.

**Compare your own figure.** The wheel does not include examples. Open the
root of the [v4.1.0 source](https://github.com/mud-the-developer/mudplot/tree/v4.1.0)
and run `python examples/paper_styles.py previews --spec figure.mplot.json`.
Choose a new output directory. The [example](../examples/paper_styles.py)
keeps the axis scales, limits, data and dimensions. It writes five editable
copies and previews without adding a layout policy. The file alone does not
identify an earlier export policy; ask the author for the render command if
you need an exact match.

**Reproduce this gallery.** Omit `--spec` in a fresh directory for the
7 × 4 inch examples below. To render the included technical example directly:

```sh
mudplot render docs/images/paper-styles/technical.mplot.json technical.png --layout-policy balanced
```

Inspect adjacent marks and both ends of each interval at final size. If two
points touch, adjust the marker size or the available height, not the data.

Each example uses the same synthetic data. Panel a shows
delay on paths A and B. Panel b shows a **separate** clock offset with supplied
bounds, not a confidence interval or the difference between paths. The dashed
horizontal line marks zero. Keep this explanation outside the artwork.

**Classic** · Fine left and bottom axes. [Edit](images/paper-styles/classic.mplot.json)

![Classic: delay by load and clock offset with bounds](images/paper-styles/classic.png)

**Technical** · Inward ticks on all four sides. [Edit](images/paper-styles/technical.mplot.json)

![Technical: boxed axes with inward ticks](images/paper-styles/technical.png)

**Modern** · Sans serif and horizontal guides. [Edit](images/paper-styles/modern.mplot.json)

![Modern: a light grid helps compare heights](images/paper-styles/modern.png)

**Minimal** · A baseline and labels without tick strokes. [Edit](images/paper-styles/minimal.mplot.json)

![Minimal: bottom axis only](images/paper-styles/minimal.png)

**Editorial** · Top and bottom rules with horizontal guides. [Edit](images/paper-styles/editorial.mplot.json)

![Editorial: serif labels and parallel rules](images/paper-styles/editorial.png)

## TeX WYSIWYG preview

```python
# Preview at the exact size/font it will have in the paper (mock text
# column + caption)
fig = (mp.plot(data).line("voltage", "current", group="order")
         .labels(x="Voltage (mV)", y="Current")
         .preview(tex="ieee", caption="Figure 1. ..."))
```

## Sizing the actual figure for a one- or two-column layout

`.tex_size(...)` applies the same column-width/font sizing as `.preview()`,
but to the figure you actually `.render()`/`.save()` — not just a mock
preview. Every layer (long titles, outside legends) is then laid out to fit
that exact size without clipping or overlap (see "Layout" below).

```python
p.tex_size("ieee", columns=1)   # a single column's width
p.tex_size("nature", columns=2) # spans the full text width (figure*)
```

## Layout: no clipped or overlapping text, at the exact configured size

`render()`/`save()` never crop or rescale the figure to fit its content —
the physical size you set (directly, via `.size()`, or via `.tex_size()`) is
what you get, which matters for TeX placement. Instead, before returning the
figure it:

- wraps titles, suptitle and axis names that would leave the figure or run into
  other text, measured against the real renderer. Math and words in brackets
  stay together where they can;
- wraps category names that would collide, or turns them by 30, 45 or 90 degrees
  if lines are not enough. Ticks and rotations that you set stay as they are;
- shows fewer dates on a date axis when their labels would touch;
- puts a named `"outside ..."` legend a few points from the axis names, in as
  many columns as fit, and reserves exact canvas space for it.

An explicit `bbox_to_anchor=[x, y]` (see below) is trusted as-is and isn't
auto-adjusted, since overlapping the plot may be a deliberate placement
choice. This uses matplotlib's own layout engine and text-measurement
renderer throughout (no custom layout system) and is a no-op for figures
that already fit — font sizes stay exactly as configured unless something
would otherwise be clipped. 3-D panels fall back to `tight_layout()` for now
since matplotlib's constrained layout doesn't support 3-D Axes well.

## Citations and links inside the figure (LaTeX-native)

A legend entry or panel title can carry a BibTeX key and/or a URL. Nothing
is baked into the image: the *paper* resolves it at compile time, so the
number in the figure is the same `[1]` as in its References list.

```python
(mp.plot(data)
    .line("x", "y", label="RANSAC",
          citation="fischler1981",             # BibTeX key
          href="https://doi.org/10.1145/358669.358692")
    .labels(title="Robust fitting")
    .title_reference(citation="hartley2003")
    .tex_size("ieee", columns=1)
    .save("fig.pgf"))                          # .pgf -> LaTeX-native export
```

```latex
\input{preamble.tex}   % or paste mudplot.PREAMBLE once
\begin{figure}\centering
  \input{fig.pgf}
  \caption{Errors of two estimators.}
\end{figure}
```

The export emits `\figcite{fischler1981}`, not `\cite{...}` directly, so the
document decides what a figure citation means:

```latex
\providecommand{\figcite}[1]{\cite{#1}}   % mudplot.PREAMBLE; \citep, \autocite, ...
```

Each backend does what it can with the same spec:

| format | citation | href |
| --- | --- | --- |
| `.pgf` | `\figcite{key}` — numbered by the paper's bibliography | `\href{url}{...}` via hyperref |
| `.svg` | dropped (nothing to resolve against) | the text becomes a clickable link |
| `.png`/`.pdf` | dropped | dropped |

Metadata is substituted into LaTeX source verbatim, so `validate()` rejects
braces/backslashes in these two fields. Links must be absolute `http`, `https`,
or `mailto` URIs; active/file/data/custom schemes, relative links, controls,
and whitespace are rejected before SVG/PGF export. Ordinary URL punctuation
like `_`/`:`/`-`/`&`/`#`/`%` remains valid.

A `group=`-ed layer can cite a *different* paper per series via
`references=` (a `{group_value: mp.Reference(...)}` dict); a group value
not in the dict gets no citation/link:

```python
(mp.plot(data).line("snr", "bler", group="method", references={
    "RANSAC": mp.Reference(citation="fischler1981", href="https://doi.org/..."),
    "J-Linkage": mp.Reference(citation="toldo2008"),
}))
```

Pull citation/href straight out of an existing `.bib` file instead of typing
keys/URLs by hand with `mp.ReferenceCatalog` (a minimal, dependency-free
reader for the common BibTeX subset real `.bib` files use -- not a full
bibliography manager):

```python
refs = mp.ReferenceCatalog.from_bib("references.bib")
ref = refs["fischler1981"]   # -> ReferenceSpec(citation=..., href=...)
# href is resolved (offline, no network access) via mp.resolve_reference_href:
# a doi field (bare, "doi:"-prefixed, or a full doi.org URL -- all normalised
# the same way) -> https://doi.org/...; else an arXiv id (eprint +
# archiveprefix/eprinttype == "arxiv", the shape arXiv's own "export bibtex"
# produces) -> https://arxiv.org/abs/...; else a plain url field; else None.
p.line("x", "y", label="RANSAC", citation=ref.citation, href=ref.href)
```

By default, PGF layout is measured against a compact numeric citation style
(`"[12]"`); pass `.reference_style(measure_text="(Author, Year)")` if your
bibliography style is longer (e.g. author-year), so legend sizing predicts
the final compiled width instead of assuming the compact default.

## Placing the legend, title, or an annotation at an exact spot

```python
p.legend(bbox_to_anchor=[0.8, 0.5])   # figure-fraction [x, y], overrides location
p.legend(location="upper left")       # bbox_to_anchor=None restores named locations
p.title_position([0.1, 0.85])         # axes-fraction [x, y]; None restores default
p.set_layer_at(layer_index, [3, 0.5]) # move a text/annotate layer (data coords)
```

For names beside their curves, one legend for all panels and panel tags, see
[paper figures without hand-placed text](PAPER_FIGURES.md). `p.edit_legend(...)`
changes single legend settings and keeps the others.

This is also what the interactive editor's draggable handles use (mouse or
arrow keys, right on the preview) — see [dashboard documentation](../dashboard/README.md).

## Figure lint / publication preflight

`validate()` checks the model. Preflight asks a different question: at the intended print size, can a reader match a mark to the correct legend entry and citation? Start from the saved spec and pass the same bibliography as the paper:

```python
spec = mp.load_spec("figure.mplot.json")
report = mp.lint_figure(spec, visual=True, bib="references.bib")
for issue in report:
    if issue.level != "ok":
        print(issue.code, issue.panel, issue.layer, issue.group, issue.legend_entry,
              issue.message)
```

The four findings answer different questions: `color-separation` checks colour separation including simulated red–green deficiencies; `grayscale-separation` checks lightness differences; `background-contrast` compares marks with their background, where the dark frame of a pale bar counts; `noncolor-cues` checks cues such as markers, dashes or hatches. Distinct shapes cannot make identical colours pass the colour check. Only named series are compared. An error bar or band that belongs to a curve is not a second series.

For ordinary line, scatter and bar series, the visual check compares marks with their legend samples. For example, `+` and `-|` both draw the same crosshatch; different spelling cannot distinguish the bars. Complex marks without a reliable comparison are left out, and one `unmeasured` note per panel says how many.

For ordinary lines and scatter plots, `marker-overlap` reports the first pair of series in each panel whose markers cover each other by half their area or more, and how many markers do. It ignores crossing strokes and overlays of the same series. Try smaller markers or a taller panel, not moving the measurements. Very large canvases can be marked unmeasured. For plain text, `missing-glyph` lists up to six character codes absent from the resolved fonts. Choose an installed font covering those characters **after** applying the paper style. Check math and TeX output separately.

`interval-marker` counts the intervals that end behind their own circle, square or diamond. Try a smaller marker, a wider cap or a detail view. Check other marker shapes, zero-width intervals and missing values against the source table; no warning is not proof of visibility.

These findings from v4.1 concern what a reader would miss or misread:

| Code | Meaning |
| --- | --- |
| `invalid-spec` (error) | The figure cannot be drawn; nothing else is checked |
| `hidden-bars` (error) | Some bars lie completely behind others |
| `bar-baseline` | The value axis does not start at zero, so bar lengths exaggerate a difference; the message gives both ratios |
| `log-loss` | Zero or negative values are missing on a log axis |
| `separate-bins` | Histograms in one panel count in different bins |
| `changing-series` | One name has two looks in different panels |
| `text-on-data`, `faint-text` | Text prints over marks, or its contrast is below 3:1 |
| `type3-font` | A PDF would embed a font as Type 3, which some publishers reject |
| `omitted-groups` | `hue_order` leaves rows out of a panel |
| `missing-colorbar` | `colorbar=True` has no numeric column to explain |
| `repeated-names` | The legend repeats the names on the axis |

Without `visual=True`, lint can reason from explicit styles and known cycles, but it has not inspected the rendered figure. Visual lint inspects supported marks and legends at the configured size. `measured: false` means **unmeasured**, not pass; `null` is for a finding that is not a measurement, such as a missing citation. A warning does not make `report.ok` false; an error does. Journal geometry, DPI, font and legend checks still apply where relevant.

A `Configured` finding measures the resolved settings; a `Rendered` finding measures the drawn figure. `measured: true` does not by itself mean the output was inspected.

Use `panel` and `layer` (zero-based indices), `group` (the actual group key, not an index) and `legend_entry` (zero-based displayed slot when known). Not every issue has all four. Never search by display label or assume the slot equals the layer index. The [two-panel example](../examples/preflight_sources.py) keeps both entries named “Model” while repairing only the second source.

When the figures are ready, [bundle them for a coauthor](OUTPUT_PROVENANCE.md). The bundle checks citation keys when given a bibliography; it does not substitute for visual preflight.

To check citation keys before compiling the paper, supply the same bibliography
the paper uses. `bib=` accepts a UTF-8 `.bib` path or an existing catalog:

```python
report = p.lint(bib="references.bib")
report = mp.lint_figure(p.spec, bib=refs)  # reuse the ReferenceCatalog above
```

```sh
mudplot lint figure.mplot.json --visual --bib references.bib --json
```

Keys are case-sensitive. In `citation="smith2020, lee2021"`, lint checks each
key separately. A missing key (`bib-missing`) or a duplicate definition
(`bib-duplicate`) is an error. The report names each affected panel title, layer,
or group. It also names unused duplicate keys. `catalog[key]` and `catalog.raw(key)`
raise `KeyError` for duplicates rather than selecting a definition; other keys
remain usable. Links without citations need no matching entry.

`--json` is optional; either output format exits with status 1 on lint errors.
Without `bib=` or `--bib`, lint checks reference syntax but does not read a
bibliography. The `.bib` path is not saved in the figure spec.

In either local editor, use **Run preflight** on the open figure. For citation checks, paste the BibTeX text; do not enter a server-side file path. The check is read-only. Follow the located source, correct its mark or citation, save a copy, reopen and run preflight again explicitly. Inspect the export at its intended print size: thresholds are not accessibility certification, and the final-size reader pilot has not been run.

## Journal profiles (publication constraints, not just a style sheet)

Each supported journal is one `JournalProfile` bundling its *style* (fonts,
line widths, conventional figure size), its *TeX geometry* (column/text
width, column count), and its *preflight constraints* (minimum font size,
recommended raster DPI, legend budget, greyscale policy) — so `.journal()`,
`.tex_size()`, and `.lint()` all agree on one definition instead of three
separate lookups:

```python
mp.AVAILABLE_JOURNALS          # ('nature', 'ieee', 'acm', 'revtex')
prof = mp.get_journal_profile("acm")
prof.columnwidth_pt            # 241.0
prof.min_font_pt               # 6.0
prof.recommended_dpi           # 300

# a profile object works anywhere a journal name does
p.journal(prof).tex_size(prof, columns=1).lint(journal=prof)
```

`mp.capabilities()["journal_profiles"]` exposes all of it as plain JSON for
agents.

## Using palettes directly

New categorical figures use **Contrast 6**. It varies both hue and lightness to help distinguish series, including under simulated red–green colour vision deficiencies. For equal visual weight, choose one of the two equal-lightness cycles. Reopening a saved figure keeps its colours. The file extension and printer never switch the palette automatically.

| Output | Python | Sample (PNG / editable spec) |
| --- | --- | --- |
| Colour, Contrast 6 | Default, or `p.palette(profile="contrast")` | [PNG](images/categorical-palettes/contrast.png) / [spec](images/categorical-palettes/contrast.mplot.json) |
| Colour, equal lightness, blue first | `p.palette(profile="equal-lightness-blue")` | [PNG](images/categorical-palettes/equal-lightness-blue.png) / [spec](images/categorical-palettes/equal-lightness-blue.mplot.json) |
| Colour, previous equal lightness, red first | `p.palette(profile="equal-lightness")` | [PNG](images/categorical-palettes/equal-lightness.png) / [spec](images/categorical-palettes/equal-lightness.mplot.json) |
| B&W, distinguish by pattern | `p.palette(profile="mono-pattern")` | [PNG](images/categorical-palettes/mono-pattern.png) / [spec](images/categorical-palettes/mono-pattern.mplot.json) |
| Colour, Lightstep 6 with markers and patterns | `p.palette(profile="lightstep")` | [PNG](images/categorical-palettes/lightstep.png) / [spec](images/categorical-palettes/lightstep.mplot.json) |
| B&W, six greys with the same markers and patterns | `p.palette(profile="mono-lightstep")` | [PNG](images/categorical-palettes/mono-lightstep.png) / [spec](images/categorical-palettes/mono-lightstep.mplot.json) |
| B&W, the same six greys without automatic cues | `p.palette(profile="mono-tones")` | [PNG](images/categorical-palettes/mono-tones.png) / [spec](images/categorical-palettes/mono-tones.mplot.json) |

![Six Lightstep grey series labelled A–F: distinct markers on the lines and matching series identified by fill patterns on the bars](images/categorical-palettes/mono-lightstep.png)

**How far apart are the colours?** We compared all 15 pairs of the final 8-bit sRGB colours under normal vision and Machado (2009) protan and deutan simulations from 0.01 to 1.00 in steps of 0.01. The minimum perceptual colour difference (ΔE00, larger is farther apart) was **20.68** for Contrast 6, **11.22** for blue-first equal lightness and **9.84** for the previous red-first cycle. Testing only normal vision and full severity gives **10.02** for the previous cycle.

For opaque Contrast 6 fills, the smallest lightness gap is **4.10 L\*** and the lowest contrast against white is **3.18:1**. The two new bar samples use `edge_color="#FFFFFF", line_width=0.36` for visible hatches on dark fills. Check text inside a fill separately. Both equal-lightness cycles convert to a single grey (`#848484`), so keep markers or patterns for print. `mono-pattern` uses this grey. The two grey Lightstep profiles preserve the original luminance order with a minimum gap of **4.83 L\***. These measurements do not guarantee readability for every reader or printer.

```python
p = mp.plot(data).line("x", "y", group="method")
p.save("colour.svg")
p.palette(profile="mono-pattern").save("patterns.pdf", layout_policy="smart-print")
p.palette(profile="mono-lightstep").save("lightstep-print.pdf")
```

The colour and grey Lightstep samples use the same six markers: circle, square, up-triangle, diamond, down-triangle and filled plus. Their bar fills are solid, diagonal, crossed, dotted, reverse diagonal and rings. Grouped lines and scatter, including swarmplots, use the series marker; grouped `bar`, `barh`, `barplot` and `countplot` repeat their fill in the legend. A categorical hue can supply these cues too. An explicit marker, independent style mapping or per-bar hatch takes precedence. Multiple separately labelled 2-D line, scatter or bar series also get cues; an individual series stays plain. Use direct labels when a cycle repeats.

For a closer look at the six line markers, see the [line-only chart](images/lightstep-6.png) or [open its spec](images/lightstep-6.mplot.json).

Native grouped `bar`/`barh` also honour an enabled hatch cycle outside Lightstep. When `geometry.styles` deliberately gives individual bars different fills, the group's legend sample shows its first drawn rectangle; use a direct label for a within-group exception.

With `mono-pattern`, use `hue="method", style="method"` on semantic scatter or `semantics={"hue": "method", "style": "method"}` on swarms. Pie wedges do not acquire hatches; use distinct tones or direct labels. Continuous colourmaps are unchanged. Older saved Lightstep greys with `redundant_encoding: false` reopen as `mono-tones`; nothing is rewritten.

Both editors offer **Categorical palette**. To make a separate edition from a saved file, save `{"type":"SetPalette","profile":"mono-pattern"}` in `palette.json`, then run `mudplot apply figure.mplot.json palette.json -o print.mplot.json`. Profiles use ordinary FigureSpec `0.1` fields. `profile="legacy"` restores the original generator **and its default settings**; use `.palette(colors=None)` to keep your tuned generator parameters instead. The `publication` theme still selects `soft`; apply the theme before selecting a palette.

```python
pal = mp.color_palette(5, "qualitative")   # lightness jitter + hue contrast
print(pal.hex, pal.min_delta_e())
print(pal.report())      # includes final HEX metrics and explicit evaluation conditions
cmap = mp.color_palette(256, "sequential").to_cmap()

# Named, pre-verified presets (measured CVD-safe + true-greyscale-safe up to
# a documented category count -- see mp.capabilities()["palette_presets"]):
pal = mp.color_palette(6, "qualitative", preset="paper")   # or "vivid" / "soft"
p = mp.plot(data).line("x", "y", group="g").palette(preset="paper")

# Bar/box/violin fills also cycle a hatch pattern per group by default
# (ThemeSpec.hatches). Patterns repeat after their finite cycle; inspect the
# actual print size rather than treating colour/hatch count as a guarantee.
p2 = mp.plot(data).bar("category", "value", group="g")  # colour + hatch
p3 = p2.encoding(redundant_encoding=False)               # colour only
```

`Palette.report()` measures exported **8-bit HEX sRGB**, including quantization;
its `evaluation` records normal vision, selected CVD types, Machado 2009 full
severity, and existing ΔE00 ≥ 8 / L* gap ≥ 3 thresholds. The float `srgb` metric
methods can differ slightly. These are measured flags, not accessibility/print
certification; outside the preset's pre-verified count, inspect a fresh report.
`hue_start` seeds deterministic sampling; there is no random-seed option.
