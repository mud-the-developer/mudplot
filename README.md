# mudplot

[한국어](README.ko.md) · [Guide](docs/GUIDE.md) · [Documentation site](https://mud-the-developer.github.io/mudplot/en/)

mudplot is a Python library for scientific figures built on Matplotlib. Save an editable FigureSpec **0.1** alongside publication output, and check colour palettes under documented colour-vision and greyscale conditions.

## Install

For the **v2.3.0** terminal viewer, use **Python 3.11 or later** and run `python -m pip install '.[render]'` from this checkout. If installing a wheel, check [GitHub Releases](https://github.com/mud-the-developer/mudplot/releases) first. Once the v2.3.0 wheel is published, its install command is:

```sh
python -m pip install 'mudplot[render] @ https://github.com/mud-the-developer/mudplot/releases/download/v2.3.0/mudplot-2.3.0-py3-none-any.whl'
```

Releases are distributed through GitHub, not PyPI. See the [CLI guide](docs/AUTOMATION.md) to create a figure from a table, or the [preflight guide](docs/PUBLICATION.md#figure-lint--publication-preflight) to check a saved figure.

## Quickstart

```python
import matplotlib.pyplot as plt
import mudplot as mp

data = {"voltage": [1, 2, 3], "current": [2, 4, 3], "order": ["synthetic"] * 3}
fig = (
    mp.plot(data)
    .line(x="voltage", y="current", group="order")
    .labels(x="Voltage (mV)", y="Current (μA)")
    .theme("paper").journal("nature")
    .save("fig.pdf")
)
plt.close(fig)
```

Run `mudplot view docs/images/plots/line.mplot.json` for a read-only preview. On Linux or macOS, [compare it with a grouped scatter plot](docs/AUTOMATION.md#preview-a-saved-figure-in-the-terminal): `mudplot view --browse docs/images/plots/line.mplot.json docs/images/terminal-scatter.mplot.json`.

Continue with the [installation guide](docs/INSTALL.md), [executable workflows](examples/README.md), [plot gallery](docs/PLOT_GALLERY.md) or [API reference](docs/REFERENCE.md). The source guides work on GitHub before the documentation site is deployed.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
