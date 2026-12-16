# mudplot

[한국어](README.ko.md) · [Guide](docs/GUIDE.md) · [Documentation site](https://mud-the-developer.github.io/mudplot/en/)

Make scientific figures in Python with Matplotlib. Save the data and styling in
an editable `.mplot.json` file, then export at the size you will print.

## Install

**v4.0.0** · Python 3.11 or later · [GitHub Releases](https://github.com/mud-the-developer/mudplot/releases)

```sh
python -m pip install 'mudplot[render] @ https://github.com/mud-the-developer/mudplot/releases/download/v4.0.0/mudplot-4.0.0-py3-none-any.whl'
```

## Make a paper figure

```python
import matplotlib.pyplot as plt
import mudplot as mp

data = {"load": [10, 30, 50, 70, 90], "delay": [4, 6, 11, 16, 24]}
plot = (mp.plot(data).line("load", "delay", marker="o")
        .labels(x="Load (%)", y="Delay (ms)").size(3.5, 2.5).style("technical"))
mp.save_spec(plot.spec, "fig.mplot.json")
plt.close(plot.save("fig.pdf", layout_policy="balanced"))
```

[Compare five paper styles](docs/PUBLICATION.md#paper-styles). `balanced` fits
marks to the print area without editing the file. Use it again on export:

```sh
mudplot lint fig.mplot.json --visual --layout-policy balanced
mudplot render fig.mplot.json fig.svg --layout-policy balanced
```

[Install](docs/INSTALL.md) · [Tables and terminal previews](docs/AUTOMATION.md) · [Gallery](docs/PLOT_GALLERY.md) · [Python reference](docs/REFERENCE.md) · [Share a figure bundle](docs/OUTPUT_PROVENANCE.md)

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
