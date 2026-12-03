"""Select ordinary CI lanes from two commit trees, never a qualification matrix.

Rules name *consumers*, not re-exports. Unmapped Python/runtime changes cost one
Python suite rather than guessing that a similarly named test is sufficient.
All policy inputs come from Git objects; no module from the diff is imported.
"""

from __future__ import annotations

import argparse
import ast
import io
import json
import os
import re
import subprocess
from collections import defaultdict
from itertools import chain
from pathlib import PurePosixPath

LANES = ("rust", "browser", "tex", "schema", "package", "audit", "workflow")
POLICY = (
    "select_ci ci_reuse affected_execution required_test_paths review_ci_effects "
    "supply_chain_policy release_preflight"
)
RUST_TESTS = (
    "rust_specialized_controls box_editor_browser boxen_editor_browser "
    "swarm_editor_browser violin_editor_browser statistical_editor_browser"
)
TEX_TESTS = (
    "references review_pgf_bundle review_string_boundaries signal_spectra "
    "box_workflow violin_workflow"
)
SCHEMA_TESTS = (
    "schema_export capabilities_consistency json_schema_compat review_generated_drift"
)
COLOR = (
    "convert distance_cvd palette palette_design palette_presets "
    "review_color_references review_palette_reports review_redundant_encoding "
    "visual_quality lint bugfixes review_visual_contracts review_projection_colours "
    "smart_quality property_based spec_roundtrip known_behaviors agent no_deps "
    "heatmap_options review_optional_errors dashboard matrix_options_v2 "
    "shared_semantics"
)
BARS = (
    "native_bar_pie native_planar_geometry bar_uncertainty raw_group_order "
    "review_group_identity review_numeric_geometry bugfixes temporal_native "
    "histogram_fill histogram_statistics weighted_counts categorical_scales "
    "review_layer_limits review_bivariate_limits review_layout_boundaries new_layers"
)
# Each row is a semantic domain. Builders, CLI subprocesses, dispatch by layer
# kind and native artist assertions often share *no* direct Python import.
DOMAINS = (
    ("bib", "bib lint references agent review_offline_execution"),
    ("_native_bars", BARS),
    (
        "_native_geometry _native_geometry_render _native_annotations",
        BARS + " native_annotations coordinate_pipeline review_annotation_alpha",
    ),
    (
        "tex",
        TEX_TESTS + " tex bugfixes journal_profiles review_preset_sizes",
    ),
    ("_spectrum", "signal_spectra temporal_raw review_layer_limits schema_export"),
    ("_stairs _stairs_render", "stairs stairs_n04 temporal_native temporal_secondary"),
    ("_stem _stem_render", "stem stem_n03 temporal_native temporal_secondary"),
    ("_vector _vector_render", "vectors_n09 review_projection_colours temporal_native"),
    (
        "_spatial _spatial_render",
        "spatial_n10 review_projection_colours matrix_options_v2",
    ),
    (
        "_lanes _lanes_render",
        "native_lanes_n05_n06 broken_barh eventplot temporal_native",
    ),
    (
        "_histogram _histogram_bins",
        "histogram_bin_rules histogram_binning histogram_fill histogram_modes "
        "histogram_statistics statistical_plots temporal_distributions joint_binned "
        "weighted_statistics review_layer_limits",
    ),
    (
        "_swarm _swarm_scope _swarm_semantics",
        "swarm swarm_categorical_size swarm_facets swarm_semantics swarm_shared_sizes "
        "swarm_sizes swarm_workflow swarm_editor_browser live_facet_template",
    ),
    (
        "_regression _regression_inference _regression_model _regression_render "
        "_regression_semantics _regression_semantics_render",
        "regression_f01 regression_models regression_weights regression_workflow "
        "review_numeric_geometry review_regression_degenerate review_optional_errors "
        "raw_group_order editor_browser",
    ),
    (
        "data",
        "data no_deps bugfixes review_data_contracts review_data_edges "
        "review_table_formats review_scalar_boundaries review_sql_ownership "
        "review_temporal_precision review_missing_data temporal_coordinates "
        "review_json_contracts",
    ),
    (
        "store",
        "reducer bugfixes review_state_contracts review_state_machine property_based "
        "history_immediate_transitions history_profile review_history_checkpoint "
        "review_history_policies review_editor_paths dashboard_editor",
    ),
    ("_lint _quality _recommend", COLOR + " recommend_precision bib journal_profiles"),
    ("schema capabilities docs", SCHEMA_TESTS + " agent completeness full_hdr"),
)

# Rust includes these bytes, shells into Python, and opens these examples and
# fixture documents in its smoke script. Python package imports alone miss this.
RUST_INPUTS = {
    "dashboard/static/editor.js",
    "dashboard/static/htmx.min.js",
    "examples/regression_modes.py",
    "examples/clustered_profiles.py",
    "mudplot/_editor.py",
    "mudplot/__main__.py",
    "mudplot/capabilities.py",
    "mudplot/actions.py",
    "mudplot/spec.py",
    "mudplot/io.py",
    "mudplot/_render.py",
    "mudplot/validate.py",
    "mudplot/reducer.py",
    "schemas/capabilities.json",
    "scripts/rust_editor_smoke_test.py",
    "scripts/check_python_bridge_paths.py",
    "scripts/check_request_body_limits.py",
    *(
        f"tests/fixtures/review_{name}.json"
        for name in (
            "full_spec_fields",
            "render_tokens",
            "http_boundaries",
            "json_boundaries",
            "state_paths",
        )
    ),
}
FIXTURES = {
    "review_full_spec_fields.json": "review_full_spec_fields",
    "review_render_tokens.json": "review_json_policies",
    "review_http_boundaries.json": "review_http_boundaries",
    "review_json_boundaries.json": "review_json_boundary_paths dashboard_editor",
    "review_state_paths.json": "review_editor_paths",
    "sharma_ciede2000.txt": "review_color_references distance_cvd",
    "state_machine_regressions.json": "review_state_machine",
}
DOC_CONTRACTS = {
    "README.md": "review_doc_contracts review_redundant_encoding",
    "README.ko.md": "review_doc_contracts review_redundant_encoding",
    "docs/INSTALL.md": "review_doc_contracts",
    "docs/INSTALL.ko.md": "review_doc_contracts",
    "docs/REVIEW_DECISION.md": "review_doc_contracts",
    "docs/PERFORMANCE.md": "review_performance_guidance",
    "docs/PERFORMANCE.ko.md": "review_performance_guidance",
    "docs/OUTPUT_PROVENANCE.md": "review_provenance_recipe",
    "docs/images/heatmap_controls.mplot.json": "matrix_options_v2",
    "docs/images/visual_after.mplot.json": "visual_quality",
}


def names(stems: str) -> set[str]:
    return {f"tests/test_{stem}.py" for stem in stems.split()}


def is_test(path: str) -> bool:
    name = PurePosixPath(path).name
    return (
        path.startswith("tests/")
        and name.endswith(".py")
        and (name.startswith("test_") or name.endswith("_test.py"))
    )


def git(*args: str, data: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", *args], input=data, stdout=subprocess.PIPE, check=True
    ).stdout


def tree(head: str) -> dict[str, tuple[bytes, bytes]]:
    files = {}
    for row in git("ls-tree", "--full-tree", "-rz", head).split(b"\0")[:-1]:
        meta, path = row.split(b"\t", 1)
        mode, _, oid = meta.split()
        files[os.fsdecode(path)] = (mode, oid)
    return files


def test_callers(files: dict[str, tuple[bytes, bytes]]) -> dict[str, set[str]]:
    """Index test imports, pytest_plugins and subprocess `-m` example names.

    Index test helpers too, including non-collected modules. Match unqualified
    helper imports by basename (pytest prepends test directories); ambiguous
    basenames deliberately include both sets of consumers.
    """
    sources = {
        p: oid
        for p, (mode, oid) in files.items()
        if p.startswith("tests/") and p.endswith(".py") and mode.startswith(b"100")
    }
    blobs = io.BytesIO(
        git(
            "cat-file",
            "--batch",
            data=b"".join(oid + b"\n" for oid in sources.values()),
        )
    )
    callers: dict[str, set[str]] = defaultdict(set)
    for path in sources:
        _, _, size = blobs.readline().split()
        module = ast.parse(blobs.read(int(size)), filename=path)
        blobs.read(1)  # cat-file batch record delimiter
        for node in ast.walk(module):
            if isinstance(node, ast.Import):
                refs = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                parent = node.module or ""
                refs = [parent, *(f"{parent}.{a.name}" for a in node.names)]
            elif isinstance(node, ast.Assign) and any(
                isinstance(t, ast.Name) and t.id == "pytest_plugins"
                for t in node.targets
            ):
                for part in ast.walk(node.value):
                    if isinstance(part, ast.Constant) and isinstance(part.value, str):
                        callers[part.value.rsplit(".", 1)[-1]].add(path)
                continue
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                refs = [node.value]  # also pytest_plugins and python -m
            else:
                continue
            for ref in refs:
                if ref.startswith(("mudplot.", "dashboard.", "scripts.", "examples.")):
                    callers[ref].add(path)
                # Imports from tests.helpers, .helpers, or simply helpers.
                elif isinstance(node, (ast.Import, ast.ImportFrom)) or ref.startswith(
                    ("test_", "tests.")
                ):
                    callers[ref.rsplit(".", 1)[-1]].add(path)
    return callers


def with_test_callers(roots: set[str], imports: dict[str, set[str]]) -> set[str]:
    """Follow consumers through test helpers/plugins, including removed roots."""
    seen = set(roots)
    pending = list(roots)
    while pending:
        for caller in imports.get(PurePosixPath(pending.pop()).stem, ()):
            if caller not in seen:
                seen.add(caller)
                pending.append(caller)
    return seen


def select(base: str, head: str) -> dict:
    if not all(re.fullmatch(r"[a-fA-F0-9]{40}", rev) for rev in (base, head)):
        raise ValueError("base and head must be full 40-hex commit IDs")
    head = head.lower()
    if git("rev-parse", "--verify", "HEAD").strip().decode() != head:
        raise ValueError("head does not match the checked-out HEAD")
    files = tree(head)
    available = {p for p in files if is_test(p)}
    if not available:
        raise ValueError("head has no tracked Python tests")
    # Missing objects on shallow checkouts/detached initial pushes are normal.
    # A diff error after establishing the base exists is not an empty diff.
    obj = subprocess.run(["git", "cat-file", "-t", base], capture_output=True)
    broad = base == "0" * 40 or obj.returncode != 0
    if not broad and obj.stdout.strip() != b"commit":
        raise ValueError("base is not a commit")
    changed = (
        set(files)
        if broad
        else {
            os.fsdecode(p)
            for p in git(
                "diff",
                "--no-ext-diff",
                "--ignore-submodules=none",
                "--no-renames",
                "--name-only",
                "-z",
                base,
                head,
                "--",
            ).split(b"\0")[:-1]
        }
    )
    lanes = dict.fromkeys(LANES, broad)
    tests = set(available) if broad else set()
    lint = {p for p in changed if p.endswith(".py") and p in files}
    removed = changed - files.keys()
    rust_tests = names(RUST_TESTS)
    policy_tests = names(POLICY) | {
        p for p in available if p.startswith(("tests/test_ci_", "tests/test_affected_"))
    }

    def add(stems: str) -> None:
        # Do not silently drop a whole domain if a later refactor moves its tests.
        tests.update(names(stems) & available or available)

    # The sdist manifest asserts *presence*, not prose contents. Track deletions
    # of its members without making each edit to a packaged guide run Python.
    if removed and "scripts/check_wheel.py" in files:
        manifest = ast.parse(git("show", f"{head}:scripts/check_wheel.py"))
        lanes["package"] |= any(
            isinstance(n, ast.Constant)
            and isinstance(n.value, str)
            and n.value in removed
            for n in ast.walk(manifest)
        )

    imports = (
        test_callers(files)
        if not broad and any(p.endswith(".py") for p in changed)
        else {}
    )

    for path in changed if not broad else ():
        pp = PurePosixPath(path)
        stem = pp.stem
        direct_tests: set[str] = set()
        if path.endswith(".py") and not path.startswith("tests/"):
            # Exact module imports catch cross-domain consumers even when the
            # feature table names a different family. Do not walk __init__.
            module = path[:-3].replace("/", ".").removesuffix(".__init__")
            direct = imports.get(module, set())
            direct_tests = with_test_callers(direct, imports) & available
            tests.update(direct_tests)
            lanes["rust"] |= bool(direct_tests & rust_tests)
        if path in RUST_INPUTS:
            lanes["rust"] = True
        if path in RUST_INPUTS or path == "dashboard/static/htmx.LICENSE":
            lanes["package"] = True
        if path in {"mudplot/spec.py", "mudplot/actions.py", "mudplot/__main__.py"}:
            lanes["schema"] = True
        if path.startswith("tests/") and path.endswith(".py"):
            # Follow helper/plugin edges transitively, even for a deleted helper.
            seen = with_test_callers({path}, imports)
            tests.update(seen & available)
            if path in policy_tests or stem.startswith(("test_ci_", "test_affected_")):
                lanes["workflow"] = True
                tests.update(policy_tests & available or available)
            if pp.name == "conftest.py":
                # autouse, browser and TeX fixtures affect all descendants.
                tests.update(p for p in available if p.startswith(f"{pp.parent}/"))
                lanes["rust"] |= path == "tests/conftest.py"
            elif not seen & available:
                # Test removal with no surviving importer: run contract sentinels.
                # A new/unmapped helper could participate in collection dynamically.
                if is_test(path):
                    add("property_based no_deps")
                else:
                    tests.update(available)
            lanes["rust"] |= bool(seen & rust_tests)
        elif path.startswith(".github/") or path in {
            "scripts/select_ci.py",
            "scripts/ci_reuse.py",
            "scripts/run_affected.py",
            "scripts/check_release_source.py",
            "scripts/check_release_version.py",
            "scripts/check_required_test_paths.py",
        }:
            lanes["workflow"] = True
            lanes["rust"] |= path.startswith(".github/actions/rust-checks/")
            tests.update(policy_tests & available or available)
            if path.endswith("check_release_version.py"):
                add("review_editor_assets")
        elif path in {"pyproject.toml", "uv.lock"}:
            # Runtime/toolchain/collection/build configuration in one file.
            tests.update(available)
            lanes.update(dict.fromkeys(("audit", "package", "rust", "schema"), True))
            lint.update(p for p in files if p.endswith(".py"))
        elif path.startswith(
            ("scripts/audit_dependencies.", "scripts/check_minimum_versions.")
        ) or path.endswith(".py.lock"):
            lanes["audit"] = True
            add("review_ci_effects supply_chain_policy")
        elif path == "scripts/install_ci_tex.sh":
            lanes["tex"] = True
            add(TEX_TESTS + " required_test_paths review_ci_effects")
        elif path in DOC_CONTRACTS:
            add(DOC_CONTRACTS[path])
            lanes["package"] |= path == "README.md"
        elif path in {
            "docs/REFERENCE.md",
            "docs/PLOT_GALLERY.md",
            "scripts/check_schema_sync.py",
            "scripts/render_docs_demo.py",
        } or path.startswith("schemas/"):
            lanes["schema"] = True
            add(SCHEMA_TESTS)
        elif path.startswith("tests/fixtures/"):
            if pp.name in FIXTURES:
                add(FIXTURES[pp.name])
            else:
                tests.update(available)
            lanes["package"] |= pp.name == "sharma_ciede2000.txt"
        elif path.startswith("docs/images/plots/"):
            lanes["package"] = True
            add("dashboard schema_export")
        elif (
            path.endswith(".md")
            or (
                path.startswith(("docs/images/", "docs/review_evidence/"))
                and pp.suffix in {".png", ".svg", ".pdf", ".json", ".jpg"}
            )
            or path == "docs/VISUAL_REVIEW.html"
        ):
            # Ordinary publication inputs; the separate Pages workflow owns them.
            pass
        elif path.startswith("mudplot-editor/"):
            lanes["rust"] = True
            add(RUST_TESTS + " review_editor_assets capabilities_consistency")
            lanes["package"] |= pp.name in {
                "Cargo.toml",
                "Cargo.lock",
                "default_spec.json",
            }
            if pp.name in {"Cargo.toml", "Cargo.lock"}:
                add("release_preflight")
        elif path in {"dashboard/markdown_lite.py", "dashboard/site.py"}:
            add("dashboard review_accessibility")
        elif path.startswith("dashboard/") or path in {
            "mudplot/_editor.py",
            "scripts/editor_smoke_test.py",
        }:
            add(
                "dashboard dashboard_editor review_accessibility "
                "review_http_boundaries review_editor_paths review_editor_assets"
            )
            tests.update(p for p in available if p.endswith("browser.py"))
            if path == "dashboard/plot_gallery.py":
                lanes["schema"] = lanes["package"] = True
                add("schema_export review_generated_drift")
            if path == "mudplot/_editor.py":
                add(RUST_TESTS)
        elif path in RUST_INPUTS and path.startswith("scripts/"):
            add(RUST_TESTS + " review_ci_effects memory_probe")
        elif path.startswith("examples/plots/"):
            lanes["schema"] = lanes["package"] = True
            add("dashboard schema_export review_generated_drift")
        elif path.startswith("examples/") and path.endswith(".py"):
            if not direct_tests:
                tests.update(available)  # example without an indexed consumer
        elif path == "scripts/profile_history_costs.py":
            add("history_profile")
        elif path.startswith("mudplot/color/") and path.endswith(".py"):
            add(COLOR)
        elif path.startswith("mudplot/") and path.endswith(".py"):
            if stem in {"schema", "docs", "capabilities"}:
                lanes["schema"] = True
            # These drive a regression smoke example and the Rust swarm forms.
            lanes["rust"] |= stem.startswith(("_regression", "_swarm"))
            for modules, consumers in DOMAINS:
                if stem in modules.split():
                    add(consumers)
                    break
            else:
                tests.update(available)  # shared spec/render/validate or unmapped
        elif path in {
            "scripts/check_wheel.py",
            "LICENSE",
            "mudplot/_matplotlib_notice.txt",
            "mudplot/py.typed",
            ".gitignore",
            ".gitattributes",
        }:
            lanes["package"] = True
        elif path.startswith("site/"):
            pass  # Pages builds and checks the site; no Python suite covers it.
        else:
            tests.update(available)  # unknown code/config/asset: never quietly skip

    lanes["browser"] |= bool(tests & rust_tests) or any(
        p.endswith("browser.py") for p in tests
    )
    lanes["tex"] |= bool(tests & names(TEX_TESTS))
    for path in chain(tests, lint):
        if not files[path][0].startswith(b"100"):
            raise ValueError(f"refusing non-regular selected path: {path!r}")
    if any("::" in p for p in tests):
        raise ValueError("pytest node IDs are ambiguous for test paths containing '::'")
    return {"tests": sorted(tests), "lint": sorted(lint), **lanes}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--base", required=True)
    parser.add_argument("--head", required=True)
    args = parser.parse_args()
    try:
        plan = select(args.base, args.head)
    except (ValueError, SyntaxError, subprocess.CalledProcessError) as exc:
        parser.exit(1, f"CI selection failed: {exc}\n")
    print(json.dumps(plan, separators=(",", ":")))


if __name__ == "__main__":
    main()
