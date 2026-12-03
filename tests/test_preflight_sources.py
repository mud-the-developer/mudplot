"""The publication example is an end-to-end Python and CLI repair contract."""

import json
import subprocess
import sys

import mudplot as mp
from examples.preflight_sources import main


def test_repair_only_one_of_two_identical_labels(tmp_path):
    main(tmp_path)
    directory = tmp_path / "preflight-sources"
    bib = directory / "refs.bib"
    draft, fixed = (directory / f"{name}.mplot.json" for name in ("draft", "fixed"))
    original = mp.load_spec(draft)
    repaired = mp.load_spec(fixed, strict_fields=True)
    expected = original.to_dict()
    expected["panels"][1]["layers"][1]["citation"] = "studyB"
    assert repaired.to_dict() == expected
    for path, spec, status in ((draft, original, 1), (fixed, repaired, 0)):
        result = subprocess.run(
            [
                sys.executable,
                "-m",
                "mudplot",
                "lint",
                str(path),
                "--strict-fields",
                "--bib",
                str(bib),
                "--visual",
                "--json",
            ],
            text=True,
            capture_output=True,
            timeout=30,
        )
        assert result.returncode == status, result.stderr
        payload = json.loads(result.stdout)
        report = mp.lint_figure(spec, visual=True, bib=bib)
        # Both public interfaces identify the same source; font metrics may
        # legitimately vary across independent renderer processes.
        fields = (
            "code",
            "panel",
            "layer",
            "group",
            "legend_entry",
            "level",
            "measured",
        )
        assert [tuple(i[k] for k in fields) for i in payload["issues"]] == [
            tuple(getattr(i, k) for k in fields) for i in report
        ]
        assert payload["ok"] is (status == 0)
        missing = [i for i in report if i.code == "bib-missing"]
        assert [(i.panel, i.layer, i.legend_entry) for i in missing] == (
            [(1, 1, 1)] if status else []
        )
