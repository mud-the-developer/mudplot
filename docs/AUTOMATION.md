# FigureSpec, CLI and local editors

`FigureSpec` **0.1** is the shared wire format. Keep the original before editing an older file. See the [compatibility policy](COMPATIBILITY.md), [JSON Schema](../schemas/figure_spec.schema.json) and [engine reference](REFERENCE.md).

## Save/load a spec (the same format used by the Rust editor)

```python
p = mp.plot(data).line("x", "y")
json_text = p.to_json()               # .mplot.json
p2 = mp.Plot.from_json(json_text)     # lossless round-trip
fig = p2.render()
```

## JSON capabilities and actions

The engine is designed to be machine-friendly: an agent can explore, build,
and render entirely through text/JSON (the human-facing side is
`dashboard/`):

```python
import mudplot as mp

caps = mp.capabilities()   # layers/themes/journals/TeX presets/action vocabulary
schema = mp.json_schema()  # full FigureSpec JSON Schema

spec = mp.apply([          # build from JSON actions without render/I/O effects
    {"type": "SetData", "columns": {"x": [1, 2, 3], "y": [1, 4, 9]}},
    {"type": "AddLayer", "layer": {"type": "line", "x": "x", "y": "y"}},
    {"type": "SetAxisLabel", "axis": "x", "text": "X"},
    {"type": "SetTheme", "name": "paper"},
])
issues = mp.validate(spec)  # side-effect-free pre-render agent feedback
mp.save(spec, "fig.pdf")   # effect (calls assert_valid internally)

# build history (replay/undo)
p = mp.plot(data).line("x", "y").theme("paper")
log = p.action_log         # [{"type": "SetData", ...}, ...]
assert mp.apply(log).to_dict() == p.spec.to_dict()   # reproducible
```

The log holds what happened after the start. For a figure opened from a file,
replay it on that file: `mp.apply(log, spec=mp.load_spec("fig.mplot.json"))`.

## CLI (for agent/shell automation)

The v2.2 CLI can create a figure from a table without Python code. Given `runs.csv` with columns `step,method,latency_ms`:

```sh
mudplot capabilities --section cli
mudplot inspect runs.csv --json
mudplot create runs.csv --kind line --x step --y latency_ms --group method \
  --xlabel Step --ylabel 'Latency (ms)' -o figure.mplot.json --json
mudplot validate figure.mplot.json --strict-fields --json
mudplot render figure.mplot.json figure.png --json
```

In v4, add `--style classic` to `create` for a serif frame. For an existing
figure, save `{"type":"SetStyle","name":"technical"}` in `frame.json`, then run
`mudplot apply figure.mplot.json frame.json -o framed.mplot.json --json`.
Check `mudplot capabilities --section styles` for the actual choices; use
`--name technical` for one recipe. Older engines can read the resulting style
fields but cannot replay `SetStyle`. [Compare styles](PUBLICATION.md#paper-styles).

For automatic print sizing, store a policy in the figure with
`create --layout-policy balanced` or the action
`{"type":"SetLayoutPolicy","name":"balanced"}`. `render`, `view`, `lint --visual`,
bundles and both editors then use it. `--layout-policy` on a command overrides
the stored one and `off` ignores it; `cli.layout_policies` lists the names. For
fixed weights instead, use `create --stroke fine`, `regular` or `bold`.

```sh
mudplot lint figure.mplot.json --visual --json
mudplot render figure.mplot.json paper.pdf --json
```

`inspect` reports column names, types and missing counts, not observations. `create` accepts CSV, TSV, JSON records or JSON column maps. In delimited files empty fields mean missing; use `--missing TOKEN` for another token or `--text COLUMN` to preserve a column as text. Identifiers such as `01` stay text. Pass visual x/y roles: `barh` takes the numeric horizontal value as `--x` and the vertical category as `--y`. A histogram uses just `--x`; for a box plot use `--x VALUE` or `--x CATEGORY --y VALUE`. The quick path draws supplied data rather than choosing how to aggregate repeats. Use declarative actions for other layer types, panels or axes.

If a group label is missing, `create` reports its column and first data row (counting from 1) and writes nothing. Correct the label or explicitly decide how to handle unassigned observations; a literal `None` string is a label, not a missing cell.

The new spec embeds the selected columns, in their original row order. Unused notes or identifiers are not copied from the source table. Editing an existing spec does not remove its other columns.

### Create options

These options of `create` need v4.1. They write ordinary settings that
[later edits](PAPER_FIGURES.md) can change.

| Option | Result |
| --- | --- |
| `--kind interval` | Estimates with their bounds. Numbers as `--x` and names as `--y` list the names down the page |
| `--lower COLUMN --upper COLUMN` | Absolute bounds: error bars for `bar`, `barh`, `interval` and a `line` over named categories, a band along any other `line` |
| `--value-labels [FORMAT]` | The value written at each mark, such as `.1f%` |
| `--facet COLUMN` | One panel per value with common axes and one legend; not for `barh` |
| `--date [ZONE]` | `--x` read as ISO dates. Dates without a zone use `ZONE`, by default UTC |
| `--highlight NAME` | This series in colour, the others in grey |
| `--series-styles FILE` | Looks from a JSON object such as `{"Proposed": {"color": "#1975FB", "marker": "o"}}` |
| `--legend PLACE` | `"upper left"`, `"outside top"`, `direct` (names beside the curves) or `none` |
| `--size WIDTH HEIGHT` | Size in inches |
| `--layout-policy NAME` | A stored sizing policy |

Grouped histograms share their bins and are drawn as outlines, so no group hides
another. `barh` lists the first row on top. If `--x` holds ISO dates and `--date`
is missing, the axis shows one name per date; the JSON result says so in
`notices` with the code `iso-dates`.

To change the title and produce a patterned greyscale edition, save this as `edits.json`:

```json
[{"type":"SetTitle","text":"Latency by method","panel":0},
 {"type":"SetPalette","profile":"mono-lightstep"}]
```

`SetLegend` and `ReplaceLayer` replace every setting of a legend or layer. `UpdateLegend` and `UpdateLayer` change only what `params` names:

```json
{"type":"UpdateLayer","layer_index":0,"params":{"marker":"s","value_labels":true}}
```

`mudplot capabilities --section models --name LayerSpec` lists every field with its type, default and choices.

Run `mudplot apply figure.mplot.json edits.json -o print.mplot.json --json`. A single action object still works. Each action must leave a valid spec; no output is written until all succeed. An invalid edit reports its zero-based `action_index`. Use a different output path from both input files. Inspect individual action fields with `mudplot capabilities --section actions --name SetTitle`, and use `--section custom_categorical_palette --name mono-lightstep` for one palette.

**For automation:** in `--json` mode, `inspect`, `create`, `apply`, `validate`, `render` and `migrate` emit one stdout object with `schema: "mudplot.cli-result/1"` and `status`: `ok` (exit 0), `invalid` with `findings` (1), or `error` with `error.code` and `error.message` (2). No JSON is expected from `--help`. `lint --json` keeps its native `{ok, issues, measurements}` report on exits 0/1; exit 2 means it could not produce a lint report. A missing bibliography *file* is an execution failure; a missing *key in that file* is a `bib-missing` finding. No command interprets an unmeasured result as evidence of accessibility. For a submission, validate and lint the saved spec, then render each requested format from that same file.

v2.1.0 supports the existing-file commands below except `--strict-fields`. Table inspection and creation, action arrays, and the new machine results require v2.2.0. Check `mudplot capabilities --section cli` when automating across versions.

```bash
python -m mudplot capabilities                    # print engine capabilities as JSON
python -m mudplot schema --out s.json              # save the FigureSpec JSON Schema
python -m mudplot validate fig.mplot.json          # validate a saved spec
python -m mudplot validate fig.mplot.json --strict-fields  # check raw model keys first
python -m mudplot lint fig.mplot.json --strict-fields --visual --bib refs.bib --json
python -m mudplot render fig.mplot.json out.pdf    # render PNG/PDF/SVG/PGF by suffix
python -m mudplot apply fig.mplot.json action.json -o next.mplot.json
```

For preflight automation, inspect `issues` even when `ok` is true: warnings and unmeasured checks are not errors. Unknown model fields now yield exit 1 and an `unknown-field` finding with its input path. `mp.load_spec(path)` checks fields by default too. `--strict-fields` remains accepted for scripts shared with 2.x. `apply` is a separate operation; neither validation nor lint rewrites the file.

In the dashboard or Rust editor, **Run preflight** checks the open figure. Paste optional BibTeX **content**, not a server path. Use the reported panel, layer, group key and displayed legend slot where present; identical visible labels may refer to different sources. Edit only that source, save and reopen, then explicitly run the check again. See the [publication guide](PUBLICATION.md#figure-lint--publication-preflight).

### Hand off figures to a coauthor

Run `mudplot bundle build examples/paper_handoff/paper.json -o paper.zip`. This example also asks for PGF files, which need a TeX installation with `xelatex`. The plan names the editable input and requested formats for each figure. The archive includes outputs and a manifest, but no editable data or bibliography unless you pass `--include-specs` or `--include-bib`, respectively. A supplied bibliography is checked even when not shared. A failed build leaves the previous archive alone.

Run `mudplot bundle verify paper.zip --json` after receiving it. The core package checks the inventory and hashes without extracting files or invoking a renderer. This detects changed or missing files; it does not authenticate the sender. See the [worked example, including how to compile PGF with its images](OUTPUT_PROVENANCE.md).

### Preview a saved figure in the terminal

```sh
mudplot view figure.mplot.json                 # inline; returns to the prompt
mudplot view figure.mplot.json --mode braille  # text even in an image-capable terminal
mudplot view figure.mplot.json --mode text     # the same characters without colour
mudplot view figure.mplot.json --width 64 --height 18 > preview.txt
mudplot view --browse docs/images/plots/line.mplot.json docs/images/terminal-scatter.mplot.json
```

`view` uses the same renderer as `render`. It needs the `render` extra, but does not open a window, change the spec or write an image. Direct Kitty and Ghostty terminals show the native image by default. Elsewhere the preview uses Unicode Braille (eight dots per character) or, for encodings that cannot display it, plain ASCII. Figure and panel titles, axis names with units, and visible legend entries are also printed as text.

Simple line and scatter plots use the original series colours as the **text foreground**. Match a legend glyph such as `○` or `□` to observations in the plot, even without colour. Lines keep their native paths and may show a short label at an unambiguous right endpoint. Scatter points are never connected. Several observations can land in one character cell; where series share a cell it has no series colour. Do not infer a sample count from the number of glyphs. Hidden legend entries stay hidden. For mapped colours or sizes, filled regions, several panels and other drawings that cannot be represented this way, `view` converts the **whole native scene** to dots instead.

In the [synthetic scatter example](images/terminal-scatter.mplot.json) both methods take 6 ms at stage 3. The shared cell is neutral; the other points retain their method glyph. The two input observations remain separate in the editable file.

`--width` (20–240 columns) also wraps long captions; `--height` (5–100 rows) limits the plot, not its captions. Either option makes sizing independent of terminal dimensions, preserving the figure aspect ratio within the bounds. For plain, reproducible logs use `--mode text` or redirect the output. Character modes do not paint the background; `NO_COLOR=1` disables foreground colours. Automatic mode never sends an image through a terminal multiplexer such as tmux. Use `--mode kitty` for a directly connected compatible terminal that wasn't detected.

For keyboard browsing on Linux or macOS, both input and output must be a terminal. `--browse` fits the current window and uses characters even in Kitty. Press **n / →** for the next file, **p / ←** for the previous one, **j / ↓** or **k / ↑** to scroll, and **q** to return to the shell. Resize the window instead of passing `--width` or `--height`; `--mode kitty` is one-shot only. On Windows or in a pipe, view one file at a time.

Each page opens a regular file when you reach it. A read or render error restores the terminal and reports the page and filename. **Ctrl-C** also works while a foreground viewer loads a page. **Ctrl-Z** exits mudplot itself rather than suspending it; a wrapper may handle that key separately. No viewing operation edits a file. For publication, inspect the actual export at its intended size.

Agents can query `mudplot capabilities --section cli --name view_options` for size bounds and browsing requirements, or `--name view_modes` for display modes. `view` is a human preview, not a JSON report.

## Using the reducer / store directly

```python
from mudplot import Store, actions as A

store = Store()
store.subscribe(lambda spec, action: print("changed:", type(action).__name__))
store.dispatch(A.SetTheme("paper"))
store.dispatch(A.SetPalette(kind="qualitative", params={"hue_start": 30}))
spec = store.state          # defensive snapshot; mutate through actions
```

## Supported input data formats

`mp.plot(data)` auto-detects all of the following (the dependency-free core
never imports numpy/pandas directly — it uses duck typing):

```python
mp.plot({"x": [1, 2], "y": [3, 4]})           # dict of columns
mp.plot([{"x": 1, "y": 3}, {"x": 2, "y": 4}]) # records (list[dict])
mp.plot([[1, 3], [2, 4]])                     # 2-D rows -> auto-named c0, c1
mp.plot(df)                                   # pandas / polars DataFrame
mp.plot(np_structured_array)                  # numpy structured array
mp.plot(np_2d_array)                          # numpy 2-D -> c0, c1, ...
mp.plot(arrow_table)                          # pyarrow Table
mp.plot(cursor)                               # an executed DB-API cursor
mp.plot(conn, query="SELECT x, y FROM t WHERE run = ?", params=(run_id,))
                                              # parameterized DB-API query (sqlite)
```

Input adapters normalize common missing sentinels (`NaN`, `pd.NA`, `NaT`) to
JSON `null`, date/time values to ISO 8601 strings, and NumPy scalars to their
plain Python equivalents. Infinity and unsupported objects still fail strict
JSON validation instead of being silently rewritten. Column names must be
unique after string conversion; collisions are rejected rather than overwritten.

## Dashboard (human-facing docs + design gallery)

`dashboard/` is a separate source-tree package from the engine (a one-way
`dashboard → engine` dependency). It reuses the engine's `capabilities()` /
`reference_markdown()` and its renderer directly, producing a static site
where the **docs and the actual figures always stay in sync with the
engine**.

```bash
python -m dashboard --out dashboard/site_build
# open dashboard/site_build/index.html -> a Markdown reference of the
# engine's capabilities plus a design gallery (palette safety, redundant
# encoding, TeX preview, secondary axes, heatmaps, etc.)
```

## Rust editor

```bash
MUDPLOT_PYTHON="$PWD/.venv/bin/python" \
  cargo run --locked --manifest-path mudplot-editor/Cargo.toml
```

It shares the Python action/reducer contract instead of duplicating its
semantics. Its unauthenticated server rejects non-loopback binds/HTTP Hosts
and cross-origin browser mutations; scope and routes are documented in [`mudplot-editor/README.md`](../mudplot-editor/README.md).


The dashboard is built from the matching checkout. `python -m dashboard serve` starts the loopback editor; on its **Editor** tab, choose **Start from a sample → Complete figure drafts** to fill the Open form without applying it. See the [dashboard instructions](../dashboard/README.md) for open/export, keyboard handles and security limits.
