# mudplot: from v2.1.0 to v3.0

[한국어](V3_PLAN.ko.md)

**Decision for v3 development.** The v2.3.0 `migrate` command accepts a misspelled `panels[0].layers[0].lable` and omits it from its output; only the optional checker catches it. V3 rejects such input on open, including in both editors, without changing the `0.1` file format. The [compatibility guide](COMPATIBILITY.md) gives the recovery procedure. The [figure bundle](OUTPUT_PROVENANCE.md) delivers the separate paper-handoff milestone. The original proposal and acceptance criteria below are retained for context; no external reader study is claimed.

## Starting point

- [v2.1.0](https://github.com/mud-the-developer/mudplot/releases/tag/v2.1.0) already ships FigureSpec `0.1`, [66 registered layer types](https://github.com/mud-the-developer/mudplot/blob/v2.1.0/schemas/capabilities.json), BibTeX key checking, per-entry SVG links and LaTeX-resolved citations in PGF. These are inputs, not v3 features. Replace the historical “v2 in progress / 41 layers” introduction when the roadmap is adopted; keep the old acceptance records as history.
- The [export audit](https://github.com/mud-the-developer/mudplot/blob/bff87cf1eec8425e375583b84bd907888935bc5b/docs/VISUAL_QUALITY.md) examined 23 saved examples (61 panels). The named `paper` and `vivid` presets met the project’s red–green separation threshold at six series, `soft` at five. Lint could still pass one custom colour repeated across three series or claim redundant encoding for identical forced markers and dashes. A simulation is not a reader study.

## Milestones and exit criteria

### 2.1.1 — Correct colour and shape findings

Evaluate the colours and marks actually used by each series and its legend. Keep default rendering and the distinction between errors and advisory warnings.

**Exit:** Compare the report with exports for four cases: one colour repeated across three series; forced identical markers and dashes; two default series drawn from a three-colour palette; and separate, ungrouped solid lines. Different shapes can distinguish series, but they cannot make identical *colours* pass the colour test.

### 2.2 — Tell authors where to fix a figure

Extend `mudplot lint SPEC --visual --bib refs.bib --json`, not a second linter. Report red–green separation, greyscale, background contrast and non-colour cues separately. Identify the panel and legend entry in Python, the CLI and both local editors. Also offer strict checking of raw spec fields as an opt-in, and announce the proposed change of default in the compatibility guide and changelog.

**Exit:** Give two series the same legend text but different sources. All interfaces must identify the right entry. Fix its mark or citation, save, and reopen: the finding clears without changing observations. An unmeasured check must not pass. For a reader pilot, ask participants to match curves to labels at final print size; report actual results or say the pilot did not run.

### Separate 2.x proposal — Hand off a paper’s figures

Make the existing [provenance recipe](https://github.com/mud-the-developer/mudplot/blob/v2.1.0/docs/OUTPUT_PROVENANCE.md) usable without writing a script. An opt-in manifest names figures, their input specs, an optional shared bibliography and requested outputs. A figure ID identifies a figure; a BibTeX key identifies a cited work. Include editable specs with inline data or a bibliography only by explicit choice. Do not change ordinary `save()`.

**Exit:** A coauthor reopens two figures from an editable handoff in a fresh directory, without the original checkout. Check one- and two-column dimensions, per-entry SVG links, and a short paper compiled with PGF, its sidecars and the expected citations. A modified output fails hash verification. A missing key, repeated figure ID or failed build leaves the previous submission intact.

### 3.0 RC → 3.0 — No silent loss on reopen

Make strict reading the default only if the decision below supports it. Reject unknown **model fields** before they disappear on save. User-defined column names and group keys are data, not model fields. Keep valid supported `0.1` figures readable.

**Exit:** Open released `0.1` examples in Python, the CLI and both editors. Compare values, units, category order, physical dimensions and per-entry reference targets. A typo such as `panels[0].layers[0].lable` must identify the input location, leave the prior editor state intact and never rewrite the source.

## The 3.0 decision

The [current reader policy](https://github.com/mud-the-developer/mudplot/blob/v2.1.0/docs/COMPATIBILITY.md) allows unknown legacy dataclass fields to be ignored. That is why making strict reading the default can break a real consumer; an extra output format or a bundle cannot, by itself, justify the major. Try the 2.x preview with a downstream author or tool, publish what would stop loading and how to recover, then decide. **If opt-in checking solves the problem, keep shipping 2.x.**

Package and file versions are separate. Keep `0.1` for changes that require no new wire meaning. If an old reader could silently draw a different figure from a newly required field, use a new file version and verify that v2.1.0 rejects it. Test versionless legacy files separately from an explicit invalid version. The existing `mudplot migrate` would need a real conversion for a new version: write a new file, preserve the original and make a second conversion idempotent. Never delete an unknown field as an automatic repair.

## What stays out

- Keep Matplotlib as the canonical renderer, the core free of required dependencies and the editors local. No native Rust renderer, hosted multi-user editor, blanket Seaborn parity or PyPI rollout is required for v3.
- Use the [existing release procedure](https://github.com/mud-the-developer/mudplot/blob/bff87cf1eec8425e375583b84bd907888935bc5b/CONTRIBUTING.md#releases): affected tests on PRs, reuse only a proven identical merge, full qualification once per exact `main` release candidate. No maintainer signing key. Do not promise byte-identical plots across fonts, platforms or dependency versions.
- First PR: fix the repeated-custom-colour false pass with a real saved-output regression and a distinguishable control. Second PR: fix mark/legend agreement with forced and automatically cycled shapes. Neither needs a new file format or release matrix on the PR.
