# mudplot

[한국어](README.ko.md) · [Guide](docs/GUIDE.md) · [Documentation site](https://mud-the-developer.github.io/mudplot/en/)

mudplot is a Python library for scientific figures built on Matplotlib. Save an editable FigureSpec **0.1** alongside publication output, and check colour palettes under documented colour-vision and greyscale conditions.

**v4.0.0** is in development. [Compare the five paper styles](docs/PUBLICATION.md#paper-styles)
in this checkout. The wheel path after publication will be
`releases/download/v4.0.0/mudplot-4.0.0-py3-none-any.whl`; use the published release below for now.

## Install

Install **v3.0.0** from [GitHub Releases](https://github.com/mud-the-developer/mudplot/releases/tag/v3.0.0) with **Python 3.11 or later**:

```sh
python -m pip install 'mudplot[render] @ https://github.com/mud-the-developer/mudplot/releases/download/v3.0.0/mudplot-3.0.0-py3-none-any.whl'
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

For a submission, [build and verify a portable figure bundle](docs/OUTPUT_PROVENANCE.md). Existing valid `0.1` figures need no migration; v3 [reports unknown fields instead of dropping them](docs/COMPATIBILITY.md).

Continue with the [installation guide](docs/INSTALL.md), [executable workflows](examples/README.md), [plot gallery](docs/PLOT_GALLERY.md) or [API reference](docs/REFERENCE.md). The source guides work on GitHub before the documentation site is deployed.

[Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE)
