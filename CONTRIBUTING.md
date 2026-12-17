# Contributing to mudplot

*[한국어 / Korean: CONTRIBUTING.ko.md](CONTRIBUTING.ko.md)*

Keep changes small, reproducible, and spec-first. `FigureSpec` and actions are
the contract shared by the Python API, dashboard, saved JSON, and the Rust editor.

## Setup

Requirements: Python 3.11+ and [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/mud-the-developer/mudplot.git
cd mudplot
uv sync --locked --extra dev
```

For real-browser editor tests:

```bash
uv sync --locked --extra dev --extra browser
uv run playwright install chromium
```

TeX-dependent tests skip when no TeX engine is installed. CI runs the normal
PGF suite with Tectonic/pdflatex; the scheduled/release matrix also covers
LuaLaTeX, BibTeX, and biber.

## Documentation site

Edit the canonical Markdown in `docs/`, `examples/`, or the repository root.
Add user-facing pages to the language and navigation manifest, `site/content.mjs`,
instead of copying their contents into the app. Documentation builds use Node
22 or later and the locked dependencies in `site/`:

```sh
cd site
npm ci --ignore-scripts
npm run build
python3 scripts/check-export.py
python3 -m http.server --directory out 8000
```

PRs verify a static export under the repository prefix without reading Pages
settings. The default-branch deployment uses GitHub's configured Pages base path.
The app and its build outputs are not included in the Python source archive.

## Required CI paths and skip evidence

Ordinary PRs compare the tested merge tree with its base and run the affected
checks, including existing consumer tests. Feature pushes do not start another
matrix. To inspect the selection locally (check out `HEAD` first):

```bash
python -m scripts.select_ci --base "$(git merge-base origin/main HEAD)" --head "$(git rev-parse HEAD)"
```

The `Affected checks` result requires every selected job to pass. An unchanged
merge into `main` can reuse a successful PR run only when the tested tree, PR
head and original base match. Direct pushes and changed merge results are
checked against the pushed range; missing evidence is not a pass. Unmapped
runtime or shared configuration can select a broader check on one Python
version, not the release matrix. `CI` manual dispatch is also change-scoped.
Documentation has its own input check; Pages deploys eligible content only
from trusted `main`. Do not treat a partial or reused pass as release evidence.

Adding the terminal viewer selects its tests and the existing command-line consumers,
including subprocesses, test helpers and the Rust editor bridge. This narrower check
requires the previous entry point to be unchanged apart from registering the new
command. Changes to common parsing, dispatch or error handling still select all Python
tests. Other files in the same change can add checks; release qualification is unchanged.

A guide or image consumed by the offline dashboard also selects the relevant
dashboard or Chromium test functions. An explicit function must run, including
its parameter cases; a skip is not a pass. Changes to the dependency floor
itself exercise its isolated Python 3.11 check.

Local optional tests may skip when a tool is absent; skip is not tool execution.
Qualification and release retain JUnit reports (including skip reasons) and use
`scripts/check_required_test_paths.py` to reject missing, skipped, xfailed, failed
or duplicate required cases. A passing unrelated test cannot satisfy the gate.
Reports are bounded to64MiB UTF-8 (BOM allowed), without NUL/DTD/entity declarations;
this reader is for pytest JUnit, not a general XML/entity processing service.

| Profile | Required paths |
| --- | --- |
| `browser` | Actual legend drag when its browser test file is selected |
| `ci` | Actual browser legend drag, native PGF references, Tectonic paper compile |
| `minimum` | PGF and Tectonic in the isolated dependency floor; no browser requirement |
| `tex` | pdflatex+BibTeX, LuaLaTeX+BibTeX, LuaLaTeX+biber paper compiles |
| `release` | Browser/PGF/Tectonic plus all full TeX matrix paths |

Example for an actual full browser/reference run (not an arbitrary focused subset):

```bash
uv run pytest -q tests/test_editor_browser.py tests/test_references.py --junitxml=paths.xml
uv run python scripts/check_required_test_paths.py ci paths.xml
```

Unrelated optional skips remain visible/allowed. Required-path checks and report
uploads run after failures too; they do not repair a failed pytest/job verdict.
The Linux full matrix is Python3.11/3.12; the isolated floor is Python3.11.
Rust MSRV1.88 and Python3.12 bridge probes run on Windows/Linux. This is the tested
matrix, not proof of every OS/Python minor. UV cache suffixes separate Python,
minimum and Rust/OS lanes; dependency-lock inputs remain explicit. Nightly/release
cache stays disabled. Test artifact names include matrix identity/source SHA and
stay separate from release `dist` artifacts. JUnit identity checks are not signed
build provenance, malicious-test protection or runtime correctness certification.

## Review checklist and evidence

Use the [2026-10-16 detailed checklist](mudplot_review_checklist_detailed_2026-10-16.md)
with the [ID/evidence tracker](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/REVIEW_CHECKLIST_STATUS.md). The 150 entries
are verification tasks, not 150 confirmed bugs. Preserve existing batch/listener/
JSON/output contracts; record HEAD plus local changes, environment, command,
exit code, skips and evidence before closing an ID. Missing coverage stays open.
Full release gates and historical focused receipts are not interchangeable.

## Visual baselines and numeric meaning

Use fixed-environment images with independent data/group/axis/canvas assertions,
not image similarity alone. The [representative evidence](https://github.com/mud-the-developer/mudplot/blob/a11fa650fe938982484cb573def04769152b5d15/docs/review_evidence/visual_contract_verification.json)
includes a pixel-identical wrong-group control and a colour-only difference.
Repeat renders in the same pinned setup use zero pixel delta; exact integer data
coordinates/canvas in this fixture need no numeric slack. This is not a blanket
cross-font/OS/backend tolerance. Global averaged image error can hide a small but
important visible region; a one-channel perturbation is a measured noise control,
not approval to accept every difference below that score.

Never regenerate a failing baseline blindly. View original/control/diff, verify
semantic assertions, and record environment/source/font hashes plus reviewer role
and the reason for approval. Tests write temporary results, not repository
baselines. The new representative baseline was author-reviewed only; it is not
independent human AT/aesthetic review, and no older baseline was replaced.

## Local checks by area

Start with the affected plan above. Choose the checks for the part you changed;
the complete matrix belongs to release qualification.

```bash
uv run ruff check .
uv run ruff format --check .
uv run pyright
uv run pytest -q tests/test_bib.py tests/test_lint.py  # example: bibliography preflight
uv run --python 3.11 --locked --script scripts/check_minimum_versions.py
uv run --locked --script scripts/audit_dependencies.py
uv run python scripts/check_schema_sync.py
uv run python scripts/check_wheel.py
```

Select browser checks by filename; they do not have a `browser` marker.
If Chromium is installed, also run:

```bash
uv run pytest -q tests/test_editor_browser.py
uv run python scripts/editor_smoke_test.py
```

For `mudplot-editor/` changes, Rust 1.88+ is required:

```bash
rustup toolchain install 1.88.0 --profile minimal
cargo +1.88.0 check --locked --all-targets --manifest-path mudplot-editor/Cargo.toml
cargo fmt --check --manifest-path mudplot-editor/Cargo.toml
cargo clippy --locked --all-targets --manifest-path mudplot-editor/Cargo.toml -- -D warnings
cargo test --locked --manifest-path mudplot-editor/Cargo.toml
uv run python scripts/rust_editor_smoke_test.py
# With Chromium installed, also verify real htmx swaps under the CSP:
uv run python scripts/rust_editor_smoke_test.py --browser
```

## Focused codec and interpreter checks

```bash
uv run pytest -q tests/test_review_full_spec_fields.py
# Only when modeled fields change: regenerate the structural fixture explicitly.
uv run python tests/test_review_full_spec_fields.py
uv run python scripts/check_python_bridge_paths.py
uv run python scripts/check_request_body_limits.py
```

The codec stress fixture is schema-valid but intentionally non-renderable;
registered examples are checked separately. The interpreter probe creates and
removes a Unicode/spaced-path venv, may download the same NumPy/Matplotlib
versions, and checks PATH/environment/flag selection without changing project
packages/locks. Its startup recorder uses an exclusive .pth/module pair inside
that venv and self-checks that a foreign sitecustomize remains untouched; it does
not assume a venv-local sitecustomize wins module lookup.
CI config runs this probe on Windows and Linux; local Windows success is not
proof of an unobserved Linux job. The body probe runs sequential local
N-1/N/N+1 cases and records only actual server-PID RSS/lifetime peaks, excluding
native renderer descendants; it is not a load test or hard resource guarantee.

To exercise actual optional table libraries rather than skipped protocols:

```bash
uv run --no-sync --with pyarrow==26.0.0 --with polars==2.0.0 python -m pytest -q tests/test_review_table_formats.py tests/test_review_missing_data.py tests/test_review_sql_ownership.py
```

These are isolated test requirements, not core dependencies or lock changes.
Record the tested optional-library versions; normal/minimum environments may
skip them. The CI step imports both libraries before pytest to prevent missing
libraries from masquerading as a successful optional-adapter run.

## Project rules

- Keep the declarative core dependency-free. `spec`, actions, reducer, store, IO,
  validation, schema generation, and TeX sizing must import without NumPy or
  Matplotlib. NumPy belongs to colour effects; Matplotlib belongs to rendering.
- Route state changes through actions and `reduce()`; do not create a second
  mutation path just for the dashboard or fluent API.
- Preserve configured physical output size by default. Cropping is explicit
  (`tight=True`).
- Prefer stdlib, native Matplotlib, and existing project patterns. Do not add a
  dependency or abstraction for one small use case.
- Keep DOI/arXiv/reference resolution deterministic and offline.
- Add one focused regression test for a bug or non-trivial branch. Add a
  cross-module consistency test when a feature has multiple registries or
  generated representations.
- Update both English and Korean user-facing docs when behavior changes.
- Record user-visible changes under `CHANGELOG.md`'s **Unreleased** section.

## Schema and generated docs

Changes to spec fields, actions, capabilities, journals, or layer metadata may
require regenerating checked-in contracts:

```bash
uv run python -m mudplot schema --out schemas/figure_spec.schema.json
uv run python -m mudplot capabilities > schemas/capabilities.json
uv run python -m mudplot docs --out docs/REFERENCE.md
uv run python scripts/check_schema_sync.py
```

Do not edit generated files by hand. The final command reproduces them in a
temporary directory and fails on drift.

## Demos and dashboard

```bash
uv run python -m scripts.render_docs_demo
uv run python -m dashboard --out /tmp/mudplot-dashboard
uv run python -m dashboard serve
```

The demo command also regenerates `docs/PLOT_GALLERY.md` plus one PNG and
editable spec for every registered layer. Gallery coverage must exactly match
`capabilities.LAYER_TYPES`. Demo data must be deterministic and synthetic;
seed random generators. Avoid committing regenerated binary assets unless the
visible output intentionally changed.

Review inputs, shared/private evidence and preserved contract decisions are listed
in [review preparation](docs/REVIEW_PREPARATION.md). Keep synthetic fixture inputs
separate from scoped result receipts; do not publish raw environment/Temp logs or
unpublished research data. Targeted masking checks are not a secret-free certificate.

## Lock and isolated build checks

`uv.lock` reproduces the checkout's dev environment; it does not constrain all
users installing the wheel's declared dependency ranges. Keep fresh-install
versions and build-backend/transitive versions separate in evidence. A pinned
backend alone is not a universal byte-identical build guarantee.

`scripts/check_wheel.py` defaults to a fast contents/core check. With the locked
dev/render environment and `uv` available, also run:

```bash
uv run python scripts/check_wheel.py --render
```

This installs the wheel offline into a temporary prefix outside the checkout and
checks default/smart PNG, smart-print SVG, the installed CLI and JSON visual lint.
It borrows the active environment's render dependencies; it is not a fresh
resolver/dependency-range test. CI and release builds require this mode. The
core-only `-S` check remains independent of optional render packages.

Separately test PEP 517 isolation with fresh output directories:

```bash
uv build --sdist --out-dir dist-isolated
uv build --wheel dist-isolated/mudplot-1.1.0.tar.gz --out-dir dist-isolated
```

Use a disposable `UV_PROJECT_ENVIRONMENT` for audit installs rather than replacing
a developer's active environment. Run source-tree editors from the matching
checkout; installing the engine wheel does not install dashboard/Rust source assets.

## Releases

Create new `v*` releases from a reviewed commit on the official `main` branch.
The tag must be annotated and point directly to that commit. No SSH or GPG
signing key is needed. If you choose to sign, the release workflow still
requires GitHub to verify the signature.

After merging, check out the exact `main` commit to release, then dispatch the
**Release qualification** workflow once. It rejects a branch other than `main`
or a `main` tip different from the requested SHA:

```bash
gh workflow run qualify.yml --ref main -f candidate_sha="$(git rev-parse HEAD)"
gh run list --workflow qualify.yml --branch main --json databaseId,headSha,status,conclusion
```

Watch the matching run with `gh run watch RUN_ID --exit-status`. Both full Python
jobs, the minimum dependency floor, and Linux and Windows Rust must succeed.
Neither a partial `ci.yml` run, a tag, nor a success on a different commit can
qualify. Leave an existing successful qualification in place; do not redispatch
for the tag. The tag does not repeat those jobs. On a fresh runner, Release
rechecks tag identity, package versions and dependency advisories. It runs
the required browser, PGF and bibliography cases, including compilation of the
relocated example paper, and retains `test-results-release-<sha>`. The **full** JUnit reports belong to the
matching qualification run. Two clean `git archive` extractions of the tagged commit
must produce identical distributions, with an installed-wheel render check.
No PR artifacts or workspace test reports enter the published packages.
Check out the qualified commit, save the release notes outside the checkout, and run:

```bash
python -m scripts.check_release_source --check-qualification mud-the-developer/mudplot
uv run --locked python -m scripts.check_release_version vX.Y.Z
git -c tag.gpgSign=false tag --no-sign -a vX.Y.Z -F /tmp/mudplot-tag-message.txt
git push origin refs/tags/vX.Y.Z
```

Do not move or reuse a tag, replace assets, or create the release by hand.
The workflow publishes from the tag annotation only after verifying the
artifacts and attesting build provenance. See
[release verification](SECURITY.md#release-verification).

See [`DESIGN.md`](DESIGN.md) for architecture and
[`ROADMAP.md`](ROADMAP.md) for prioritized work. Report unpatched
vulnerabilities privately via [`SECURITY.md`](SECURITY.md), not a public issue.
