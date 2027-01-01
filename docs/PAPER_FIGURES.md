# Paper figures without hand-placed text

[한국어](PAPER_FIGURES.ko.md) · [Runnable source](../examples/paper_figure.py) · [Publication guide](PUBLICATION.md)

From v4.1 the numbers, names and tags of a figure are settings, not text at
fixed coordinates. They follow the data and the figure size. The four figures
below come from [one script](../examples/paper_figure.py) with synthetic
numbers. To redraw them, run `python -m examples.paper_figure OUT` in the source
checkout.

## Numbers and error bars on bars

![Throughput of three methods on three channels, with error bars and numbers](images/paper-figures/throughput.png)

[Editable figure](images/paper-figures/throughput.mplot.json)

```python
plot = mp.plot(data).bar(
    "channel", "rate", group="method", y_lower="low", y_upper="high", value_labels=".0f"
)
```

`value_labels` takes the format of the number: `".1f"`, `"+.2f"`, `",.0f"`,
`".1%"` or a number with a short unit such as `".1f%"` and `".0f ms"`. It works
on `bar`, `barh`, `errorbar`, `interval`, `line` and `scatter`.

- A number stands beyond its bar and beyond the error bar. In a stack, also one
  that you pile up with `geometry={"bottom": ...}`, it stands in the middle of
  its segment.
- The axis grows just enough, unless you set its limits. Then the number moves
  into the bar.
- Numbers that would collide are turned upright. A number without room is left
  out, and a warning says how many.

## Estimates with intervals

![Four changes with their intervals, listed from top to bottom, and a line at zero](images/paper-figures/effects.png)

[Editable figure](images/paper-figures/effects.mplot.json)

```python
plot = mp.plot(data).interval("part", "change", lower="low", upper="high", orient="h")
plot.vline(0).labels(x="Change in throughput without it (%)")
```

`interval` draws estimates with bounds that you supply; it computes nothing. Give
`lower` and `upper` as absolute values or `yerr` as a distance. `x` names the
categories and `y` the values, also for `orient="h"`, which lists the categories
down the page with the first row on top. `order=[...]` gives another order.

With `group` the estimates of a category stand side by side; `dodge` sets how far
apart, and `connect=True` joins the estimates of one group. Over `bar` with the
same groups each interval stands on its bar.

## Names beside the curves

![Three error curves named at their right ends and a target line with its name](images/paper-figures/error-curve.png)

[Editable figure](images/paper-figures/error-curve.mplot.json)

```python
plot.line("snr", "bler", group="method").legend(location="direct")
plot.hline(0.1, label="10% target", label_at="left")
```

With `location="direct"` each name stands in free space beside its curve. Where
the curves leave no room, the names stand right of the frame, level with the
curve ends. If the curves end together, the panel gets an ordinary legend off the
data, and a warning says so. This works for `line` and `lineplot`, and for
`errorbar` and `interval` with joined points (`line_style="-"`, `connect=True`).
The names keep citations in PGF and links in SVG.

`label_at` writes the name of a reference line on the line: `"left"`,
`"center"` or `"right"` for `hline`, `"bottom"`, `"center"` or `"top"` for
`vline`. Without `label_at` the name goes into the legend, as before.

## Several panels

![Error curves for three channels with one legend above and captions (a) to (c) below](images/paper-figures/error-panels.png)

[Editable figure](images/paper-figures/error-panels.mplot.json)

```python
plot.line("snr", "bler", group="method").facet(col="channel")
plot.shared_legend("outside top").panel_tags("(a)", position="below")
```

- `shared_legend` draws one legend at the top, the bottom or the right of the
  figure. A name that looks the same everywhere appears once.
- `panel_tags` writes `a)`, `(a)`, `a`, `(A)` or `A`. `position="below"` puts tag
  and panel title under the axis name like a subcaption, `"xlabel"` puts the tag
  in front of the axis name and `"above"` over the upper left corner.

## One look per method

```python
LOOKS = {
    "Proposed": {"color": "#1975FB", "marker": "o", "line_style": "-"},
    "Neural": {"color": "#A65300", "marker": "s", "line_style": "--"},
}
plot.series_styles(LOOKS)      # the same dictionary for every figure
plot.highlight("Proposed")     # or: one method in colour, the others in grey
```

The keys are the names a reader sees: the values of `group`, or the `label` of a
layer without groups. A look holds in every panel, also where a method is
missing. `hatch` sets the pattern of bars. A value set on a layer itself still
wins. Error bars and bands take the colour of the curve they belong to and need
no name of their own.

## Keep the sizing with the figure

```python
plot.layout_policy("balanced")
```

`render`, `save`, `lint`, bundles and both editors then use this
[sizing policy](PUBLICATION.md#balanced) without being told again. An explicit
`layout_policy=` or `--layout-policy` still wins; `off` draws the figure as
written.

## Change one setting

```python
plot.edit_layer(0, marker="s")              # everything else stays
plot.edit_legend(location="lower left")
```

In a JSON action list these are `UpdateLayer` and `UpdateLegend`:

```json
[{"type": "UpdateLayer", "layer_index": 0, "params": {"marker": "s"}},
 {"type": "UpdateLegend", "params": {"location": "lower left"}}]
```

Both editors have forms for the legend, one shared legend, the looks, the number
labels, the error columns, the panel tags and the sizing policy.

## From a table in one command

```sh
mudplot create runs.csv --kind bar --x channel --y rate --group method \
  --lower low --upper high --value-labels .0f --highlight Proposed \
  --size 3.5 2.3 --legend "outside top" --ylabel "Throughput (Mbit/s)" \
  -o throughput.mplot.json
mudplot create errors.csv --kind line --x snr --y bler --group method \
  --facet channel --xlabel "SNR (dB)" --ylabel "Block error rate" \
  -o errors.mplot.json
```

See [all options of `create`](AUTOMATION.md#create-options).

## What needs v4.1 to open

A figure that uses a setting from this page names it in the file. mudplot 4.0
refuses such a file and says which field it does not know. Other figures still
open there. See [compatibility](COMPATIBILITY.md#41-new-settings-and-redrawn-figures).
