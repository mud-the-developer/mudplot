# mudplot

[한국어](README.ko.md) · [Guide](docs/GUIDE.md) · [Documentation site](https://mud-the-developer.github.io/mudplot/en/)

Make scientific figures in Python with Matplotlib. Save the data and styling in
an editable `.mplot.json` file, then export at the size you will print.

## Install

**v4.0.1** · Python 3.11 or later · [GitHub Releases](https://github.com/mud-the-developer/mudplot/releases)

```sh
python -m pip install 'mudplot[render] @ https://github.com/mud-the-developer/mudplot/releases/download/v4.0.1/mudplot-4.0.1-py3-none-any.whl'
```

## Make a paper figure

```python
import matplotlib.pyplot as plt
import mudplot as mp

data = {
    "channel": ["Walking", "Driving", "Train"] * 2,
    "method": ["Proposed"] * 3 + ["Classic"] * 3,
    "rate": [92, 78, 61, 71, 48, 30],
}
plot = (mp.plot(data).bar("channel", "rate", group="method", value_labels=".0f")
        .labels(y="Throughput (Mbit/s)").size(3.5, 2.5).style("technical")
        .highlight("Proposed").layout_policy("balanced"))
mp.save_spec(plot.spec, "fig.mplot.json")
plt.close(plot.save("fig.pdf"))
```

Check the saved figure at its print size and export it again at any time:

```sh
mudplot lint fig.mplot.json --visual
mudplot render fig.mplot.json fig.svg
```

![Error curves for three channels with one legend and a caption under each panel](docs/images/paper-figures/error-panels.png)

Numbers on bars, names beside curves, panel tags and one legend for all panels
[follow the data](docs/PAPER_FIGURES.md) instead of sitting at fixed
coordinates. [Five paper styles](docs/PUBLICATION.md#paper-styles) set the frame,
and `balanced` fits lines and symbols to the print size.

[Install](docs/INSTALL.md) · [Paper figures](docs/PAPER_FIGURES.md) · [Tables and terminal previews](docs/AUTOMATION.md) · [Gallery](docs/PLOT_GALLERY.md) · [Python reference](docs/REFERENCE.md) · [Share a figure bundle](docs/OUTPUT_PROVENANCE.md)

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
