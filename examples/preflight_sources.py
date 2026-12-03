"""Find one missing citation among repeated legend labels using synthetic data.

Run: python examples/preflight_sources.py OUTPUT_DIRECTORY
Creates a new preflight-sources subdirectory; leaves earlier examples untouched.
"""

import argparse
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import mudplot as mp


def main(output: Path) -> None:
    out = output / "preflight-sources"
    out.mkdir(parents=True, exist_ok=False)
    draft = out / "draft.mplot.json"
    fixed = out / "fixed.mplot.json"
    bib = out / "refs.bib"
    columns = {"step": [1, 2, 3], "first": [2, 3, 4], "second": [4, 3, 2]}
    p = mp.plot(columns).layout(1, 2).size(7, 3)
    p.line("step", "first", label="Reference", citation="studyA", panel=0)
    p.line("step", "first", label="Model", citation="studyA", marker="o", panel=1)
    p.line(
        "step",
        "second",
        label="Model",
        citation="stduyB",
        marker="s",
        line_style="--",
        panel=1,
    )
    for panel, title in enumerate(("Reference", "Comparison")):
        p.labels(x="Step", y="Response (a.u.)", title=title, panel=panel)

    mp.save_spec(p.spec, draft)
    bib.write_text(
        "@misc{studyA, title={Synthetic series A}}\n"
        "@misc{studyB, title={Synthetic series B}}\n",
        encoding="utf-8",
    )
    spec = mp.load_spec(draft, strict_fields=True)
    assert mp.validate(spec) == []
    report = mp.lint_figure(spec, visual=True, bib=bib)
    (missing,) = [issue for issue in report if issue.code == "bib-missing"]
    print(f"Draft: {missing}")

    # Display labels are not identifiers. Use the lint location, not "Model".
    assert (missing.panel, missing.layer, missing.legend_entry) == (1, 1, 1)
    source = spec.panels[missing.panel].layers[missing.layer]
    assert source.citation == "stduyB"
    source.citation = "studyB"
    mp.save_spec(spec, fixed)
    reopened = mp.load_spec(fixed, strict_fields=True)
    assert reopened.data.columns == columns
    keys = [layer.citation for layer in reopened.panels[1].layers]
    assert keys == ["studyA", "studyB"]
    assert mp.validate(reopened) == []
    checked = mp.lint_figure(reopened, visual=True, bib=bib)
    assert checked.ok, str(checked)
    for suffix in ("png", "pdf", "svg"):
        figure = mp.save(reopened, str(out / f"fixed.{suffix}"))
        try:
            labels = figure.axes[1].get_legend().get_texts()
            assert [label.get_text() for label in labels] == ["Model", "Model"]
        finally:
            plt.close(figure)
    print(f"Reopened {fixed}: citation repaired; observations unchanged.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    main(parser.parse_args().output)
