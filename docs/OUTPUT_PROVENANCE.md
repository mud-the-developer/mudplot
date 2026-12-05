# Optional output provenance

## Build a portable submission

`mudplot bundle build` renders each figure at its saved physical size. It publishes one ZIP file only after the inputs, citations (if a bibliography was supplied), and all requested outputs succeed. Ordinary `save()` does not create a manifest or change behaviour.

```sh
mudplot bundle build examples/paper_handoff/paper.json -o submission.zip
mudplot bundle verify submission.zip
```

The [example plan](../examples/paper_handoff/paper.json) names two figures. Paths are relative to the plan file, not the working directory. Choose a distinct lowercase ASCII identifier such as `figure-1` for each figure. It names an archive directory, not a BibTeX entry. Supported outputs are `png`, `pdf`, `svg` and `pgf`; building PGF needs a TeX installation. An optional `bibliography` is checked even when it is not shared.

To let a coauthor reopen the editable figures, add `--include-specs`. This shares the saved files **with their inline data**. To send the **whole** supplied bibliography, including unused entries, independently add `--include-bib`. Both are off by default. Inspect the rendered figures too: omitting the editable sources does not anonymize a plot.

```sh
mudplot bundle build examples/paper_handoff/paper.json -o editable.zip --include-specs --include-bib
mudplot bundle verify editable.zip --json
python -m zipfile -e editable.zip recipient
cp examples/paper_handoff/paper.tex recipient/
cd recipient
mudplot validate figures/curves/curves.mplot.json
pdflatex -no-shell-escape paper.tex && bibtex paper && pdflatex -no-shell-escape paper.tex && pdflatex -no-shell-escape paper.tex
```

The example imports both figures as PGF so LaTeX can number the sources in place: `methodA` and `methodB` beside their respective “Model” legend entries, and `field2026` in the heatmap title. Inserting the static PDFs instead does not cite those sources in the paper.

Keep `figures/ID/` together. In LaTeX use `\usepackage{import}` and `\import{figures/field/}{field.pgf}` so embedded bitmap paths still resolve after moving the directory. `manifest.json` records file sizes and SHA-256 hashes, spec and data hashes, physical sizes, rendering versions and the primary font hash. Verification needs only the core Python package: it reads the archive without extracting, executing TeX, or rendering. It checks internal consistency, **not authorship**; anyone who can replace the archive can replace its manifest. Only compile TeX from a trusted source. Byte-identical output across different fonts, operating systems or renderer versions is not guaranteed.

Bundle limits are on **uncompressed** content: 32 MiB per editable spec, 256 MiB per other payload, and 2 GiB total. A ZIP holds at most 4,096 entries including the manifest; the manifest and ZIP directory are each limited to 2 MiB. For a larger submission, split the plan or omit the editable data. Keep the recorded mudplot version when reproducing a handoff.

## Standalone Python recipe

To customize the provenance record instead, use a fresh output directory:

```python
import hashlib
import importlib.metadata
import json
import platform
import sys
from pathlib import Path

import matplotlib.pyplot as plt
import mudplot as mp
from matplotlib import font_manager

out = Path("synthetic-provenance")
out.mkdir()
spec = mp.plot({"x": [1, 2, 3], "y": [2, 4, 3]}).line("x", "y").size(4, 3).spec
spec.dpi = 100
mp.save_spec(spec, out / "figure.mplot.json")
for fmt in ("png", "pdf", "svg"):
    figure = mp.save(spec, out / f"figure.{fmt}")
    plt.close(figure)


def digest(data):
    return hashlib.sha256(data).hexdigest()


canonical = mp.to_json(spec, indent=None, sort_keys=True).encode("utf-8")
data = json.dumps(spec.data.to_dict(), sort_keys=True, separators=(",", ":"))
font = font_manager.findfont(
    font_manager.FontProperties(family=[spec.theme.font.family])
)
environment = {
    "python": ".".join(map(str, sys.version_info[:3])),
    "system": platform.system(),
    "machine": platform.machine(),
    "mudplot": mp.__version__,
    "versions": {name: importlib.metadata.version(name) for name in ("numpy", "matplotlib")},
    "primary_font_sha256": digest(Path(font).read_bytes()),
}
manifest = {
    "spec_version": spec.version,
    "canonical_spec_sha256": digest(canonical),
    "data_sha256": digest(data.encode("utf-8")),
    "environment": environment,
    "environment_sha256": digest(json.dumps(environment, sort_keys=True).encode()),
    "outputs": {path.name: digest(path.read_bytes()) for path in sorted(out.iterdir())},
}
(out / "manifest.json").write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
```

The canonical spec hash is not the pretty JSON file's byte hash; both are present.
Hashes/versions can help compare a fixed environment, but are not an environment
lock or a cross-OS/font/backend byte guarantee. The primary font hash does not
inventory all fallback/TeX fonts or ambient settings. Add those records when the
particular workload needs them; do not silently dump an environment or home path.

Review a manifest before sharing. Hashes are **not anonymization**: small or known
data/spec spaces may be guessable. Rendered files can themselves reveal data.
The example is synthetic and includes no hostname, username, argv, input path,
credentials or environment-variable dump. No optional history/checkpoint API or
mandatory provenance metadata is introduced.
