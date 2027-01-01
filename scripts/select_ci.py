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
from itertools import chain, pairwise
from pathlib import PurePosixPath

LANES = (
    "rust",
    "browser",
    "tex",
    "schema",
    "package",
    "audit",
    "workflow",
    "floor",
    "editor",
)
CLI_ENTRY = "mudplot/__main__.py"
CLI_RESULT = "mudplot/_cli_result.py"
CLI_VIEW = "mudplot/_cli_view.py"
CLI_PATHS = (CLI_ENTRY, CLI_RESULT, CLI_VIEW)
CLI_PROCESS = "<mudplot command>"
CLI_VIEW_TESTS = (
    "terminal_view terminal_scatter terminal_browse cli_workflow "
    "no_deps review_optional_errors"
)
POLICY = (
    "select_ci ci_reuse affected_execution required_test_paths review_ci_effects "
    "supply_chain_policy release_preflight"
)
RUST_TESTS = (
    "rust_specialized_controls rust_editor_preflight box_editor_browser "
    "boxen_editor_browser swarm_editor_browser violin_editor_browser "
    "statistical_editor_browser editor_forms_browser"
)
TEX_TESTS = (
    "references review_pgf_bundle review_string_boundaries signal_spectra "
    "box_workflow violin_workflow bundle_handoff"
)
SCHEMA_TESTS = (
    "schema_export capabilities_consistency json_schema_compat review_generated_drift"
)
PREFLIGHT = "preflight_sources preflight_editor_browser rust_editor_preflight"
COLOR = (
    "convert distance_cvd palette palette_design palette_presets "
    "review_color_references review_palette_reports review_redundant_encoding "
    "lint_mark_output visual_quality lint bugfixes review_visual_contracts "
    "review_projection_colours smart_quality property_based spec_roundtrip "
    "known_behaviors agent no_deps "
    "heatmap_options review_optional_errors dashboard matrix_options_v2 "
    "shared_semantics"
)
BARS = (
    "native_bar_pie native_planar_geometry bar_uncertainty raw_group_order "
    "review_group_identity review_numeric_geometry bugfixes temporal_native "
    "histogram_fill histogram_statistics weighted_counts categorical_scales "
    "review_layer_limits review_bivariate_limits review_layout_boundaries new_layers "
    "bar_slots value_labels intervals"
)
# Each row is a semantic domain. Builders, CLI subprocesses, dispatch by layer
# kind and native artist assertions often share *no* direct Python import.
DOMAINS = (
    ("_cli_table", "cli_table cli_workflow create_options no_deps"),
    (
        "_bundle_build _bundle_format _cli_bundle",
        "bundle_build bundle_format bundle_handoff",
    ),
    (
        "_cli_result",
        "cli_workflow cli_apply cli_migrate lint strict_fields agent terminal_view "
        "create_options validation_gate",
    ),
    ("_cli_view", CLI_VIEW_TESTS),
    (
        "_terminal_view _terminal_ink _terminal_cells",
        "terminal_view terminal_scatter terminal_browse review_optional_errors",
    ),
    ("_terminal_browse", "terminal_browse"),
    ("bib", "bib lint references agent review_offline_execution " + PREFLIGHT),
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
    ("_lint", COLOR + " recommend_precision bib journal_profiles " + PREFLIGHT),
    ("_lint_marks _lint_artists", "lint lint_mark_output " + PREFLIGHT),
    ("_quality _recommend", COLOR + " recommend_precision bib journal_profiles"),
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
    CLI_ENTRY,
    CLI_RESULT,
    CLI_VIEW,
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
RUNTIME_DIRS = ("examples/", "dashboard/", "scripts/", "mudplot/")
RUNTIME_PACKAGES = frozenset(p.removesuffix("/") for p in RUNTIME_DIRS)
FLOOR_INPUTS = {
    "pyproject.toml",
    "uv.lock",
    "scripts/check_minimum_versions.py",
    "scripts/check_minimum_versions.py.lock",
}
EDITOR_INPUTS = {
    "pyproject.toml",
    "uv.lock",
    "scripts/editor_smoke_test.py",
    "dashboard/editor_server.py",
    "dashboard/editor_view.py",
    "dashboard/samples.py",
    "dashboard/markdown_lite.py",
    "dashboard/static/editor.js",
    "dashboard/static/htmx.min.js",
    "mudplot/_editor.py",
}

# Only these policy literals, never a changed filename, become pytest node IDs.
DOC_VERSIONS = ("release_preflight", "test_release_versions_currently_agree")
README_NODES = (
    DOC_VERSIONS,
    (
        "review_doc_contracts",
        "test_readme_builder_example_runs_and_closes_owned_figure",
    ),
    (
        "review_redundant_encoding",
        "test_public_docs_describe_finite_patterns_and_measured_report_conditions",
    ),
)
INSTALL = (
    "review_doc_contracts",
    "test_paired_installation_guides_state_resource_limits",
)
LINKS = (
    "dashboard",
    "test_reading_review_and_criteria_have_no_missing_local_link_targets",
)
BUILT_REVIEW = (
    "editor_browser",
    "test_built_reading_gallery_and_downloaded_spec_open_in_editor",
)
WIDTH = ("editor_browser", "test_visual_review_uses_real_desktop_and_mobile_layouts")
GENERATED_DOCS = (
    ("schema_export", "test_reference_docs_file_is_in_sync"),
    ("review_generated_drift", "test_checker_rejects_drift_then_accepts_restored_copy"),
)
DEMO_SPECS = ("schema_export", "test_demo_specs_are_current")
DOC_NODES = {
    "README.md": README_NODES,
    "README.ko.md": README_NODES,
    "CHANGELOG.md": (DOC_VERSIONS,),
    "docs/INSTALL.md": (INSTALL,),
    "docs/INSTALL.ko.md": (INSTALL,),
    "docs/REVIEW_DECISION.md": (
        (
            "review_doc_contracts",
            "test_author_review_is_not_release_or_independent_signoff",
        ),
    ),
    "docs/REFERENCE.md": GENERATED_DOCS,
    "docs/PLOT_GALLERY.md": GENERATED_DOCS,
    "docs/VISUAL_QUALITY.md": (LINKS, BUILT_REVIEW),
    "docs/VISUAL_QUALITY.ko.md": (LINKS,),
    "docs/VISUAL_REVIEW.html": (LINKS, BUILT_REVIEW, WIDTH),
    "docs/images/visual_after.png": (
        LINKS,
        (
            "dashboard",
            "test_reading_gallery_has_live_editable_layouts_and_keeps_user_notes",
        ),
    ),
    "docs/images/visual_quality.json": (WIDTH,),
    **{
        f"docs/images/visual_{kind}{size}.png": (WIDTH,)
        for kind in ("response", "endpoint")
        for size in ("", "_mobile")
    },
    "docs/images/terminal-scatter.mplot.json": (
        (
            "preflight_editor_browser",
            "test_reopen_released_terminal_figure_preserves_observations_and_axes",
        ),
        (
            "rust_editor_preflight",
            "test_reopen_released_terminal_figure_preserves_observations_and_axes",
        ),
    ),
    "docs/images/heatmap_controls.mplot.json": (
        (
            "matrix_options_v2",
            "test_legacy_01_document_reopens_with_native_text_and_raw_data",
        ),
    ),
    "docs/images/visual_after.mplot.json": (
        (
            "visual_quality",
            "test_visual_redesign_preserves_prototype_observations_and_statistics",
        ),
    ),
}
# Each whole module below consists of the one relevant documentation contract.
DOC_CONTRACTS = {
    "docs/PERFORMANCE.md": "review_performance_guidance",
    "docs/PERFORMANCE.ko.md": "review_performance_guidance",
    "docs/OUTPUT_PROVENANCE.md": "review_provenance_recipe",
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


def tree(head: str, *paths: str) -> dict[str, tuple[bytes, bytes]]:
    files = {}
    listing = git("ls-tree", "--full-tree", "-rz", head, "--", *paths)
    for row in listing.split(b"\0")[:-1]:
        meta, path = row.split(b"\t", 1)
        mode, _, oid = meta.split()
        files[os.fsdecode(path)] = (mode, oid)
    return files


def _local_cli_change(path, before, after) -> bool:
    """Prove an additive view registration or a capability-only change from Git."""
    old = before.get(path)
    new = after.get(path)
    if not old or not new or old[0] != b"100644" or new[0] != old[0]:
        return False
    blobs = [git("cat-file", "blob", entry[1].decode()) for entry in (old, new)]
    try:
        modules = [ast.parse(blob, filename=path) for blob in blobs]
    except (SyntaxError, ValueError):
        return False
    name = "build_parser" if path == CLI_ENTRY else "cli_capabilities"
    functions = []
    for module in modules:
        found = [
            n for n in module.body if isinstance(n, ast.FunctionDef) and n.name == name
        ]
        if len(found) != 1:
            return False
        functions.append(found[0])
    if path == CLI_ENTRY:
        if (
            CLI_VIEW in before
            or after.get(CLI_VIEW, (None,))[0] != b"100644"
            or b"_cli_view" in blobs[0]
            or any(
                isinstance(n, ast.Constant) and n.value == "view"
                for n in ast.walk(modules[0])
            )
        ):
            return False
        # Only this terminal pair, attached to a *new child*, may disappear.
        # No import, option, handler, default, or exit path elsewhere is ignored.
        tail = ast.parse(
            "from . import _cli_view\n"
            '_cli_view.configure(sub.add_parser("view", help=_cli_view.HELP))\n'
            "return p"
        ).body
        body = functions[1].body
        if list(map(ast.dump, body[-3:])) != list(map(ast.dump, tail)):
            return False
        del body[-3:-1]
    else:
        # The discovery payload is not the shared machine parser or error contract.
        for function in functions:
            function.body.clear()
    return ast.dump(modules[0]) == ast.dump(modules[1])


def _cli_process_reference(node: ast.AST, inert: set[ast.Constant]) -> bool:
    """Recognise process argv and embedded probes, not imports of the whole package."""
    if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant):
        # ast.walk visits the parent before its child, including module docstrings.
        inert.add(node.value)
    elif isinstance(node, ast.Constant) and isinstance(node.value, str):
        value = node.value
        if node in inert or "mudplot" not in value:
            return False
        return (
            value == "mudplot.exe"
            or "mudplot.__main__" in value
            or "mudplot import __main__" in value
            or "-m mudplot" in value
        )
    elif isinstance(node, (ast.List, ast.Tuple)):
        args = node.elts
        if args and isinstance(args[0], ast.Constant) and args[0].value == "mudplot":
            return True
        return any(
            isinstance(flag, ast.Constant)
            and flag.value == "-m"
            and isinstance(module, ast.Constant)
            and module.value in {"mudplot", "mudplot.__main__"}
            for flag, module in pairwise(args)
        )
    elif isinstance(node, ast.Call) and node.args:
        arg = node.args[0]
        if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
            if arg.value.partition(" ")[0] not in {"mudplot", "mudplot.exe"}:
                return False
            name = getattr(node.func, "attr", None) or getattr(node.func, "id", None)
            return name in {
                "Popen",
                "call",
                "check_call",
                "check_output",
                "run",
                "system",
                "which",
            }
    return False


def import_callers(
    files: dict[str, tuple[bytes, bytes]], directories: tuple[str, ...], *, cli=False
) -> dict[str, set[str]]:
    """Index imports from committed sources, without importing their code.

    Index test helpers too, including non-collected modules. Match unqualified
    helper imports by basename (pytest prepends test directories); ambiguous
    basenames deliberately include both sets of consumers.
    """
    sources = {
        p: oid
        for p, (mode, oid) in files.items()
        if p.startswith(directories) and p.endswith(".py") and mode.startswith(b"100")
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
        inert: set[ast.Constant] | None = set() if cli else None
        for node in ast.walk(module):
            if inert is not None and _cli_process_reference(node, inert):
                callers[CLI_PROCESS].add(path)
                inert = None  # one edge per module is enough
            if isinstance(node, ast.Import):
                refs = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                parent = node.module or ""
                if node.level:
                    package = path.split("/")[: -node.level]
                    parent = ".".join(filter(None, (*package, parent)))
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
                if ref.partition(".")[0] in RUNTIME_PACKAGES:
                    callers[ref].add(path)
                # Imports from tests.helpers, .helpers, or simply helpers.
                elif path.startswith("tests/") and (
                    isinstance(node, (ast.Import, ast.ImportFrom))
                    or ref.startswith(("test_", "tests."))
                ):
                    callers[ref.rsplit(".", 1)[-1]].add(path)
    return callers


def module_name(path: str) -> str:
    return path[:-3].replace("/", ".").removesuffix(".__init__")


def consumers(roots: set[str], imports: dict[str, set[str]]) -> set[str]:
    """Follow package modules by qualified name, pytest helpers by basename."""
    seen = set(roots)
    pending = list(roots)
    while pending:
        path = pending.pop()
        key = (
            PurePosixPath(path).stem if path.startswith("tests/") else module_name(path)
        )
        for caller in imports.get(key, ()):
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
    requested: dict[str, set[str]] = defaultdict(set)

    def request_nodes(*cases: tuple[str, str]) -> None:
        for stem, case in cases:
            requested[f"tests/test_{stem}.py"].add(case)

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

    cli_changes = changed.intersection(CLI_PATHS) if not broad else set()
    imports = (
        import_callers(files, ("tests/",), cli=bool(cli_changes))
        if not broad and any(p.endswith(".py") for p in changed)
        else {}
    )
    runtime_changes = (
        {p for p in changed if p.startswith(RUNTIME_DIRS) and p.endswith(".py")}
        if not broad
        else set()
    )
    runtime = (
        import_callers(files, RUNTIME_DIRS, cli=bool(cli_changes))
        if runtime_changes
        else {}
    )
    lanes["editor"] |= bool(changed & EDITOR_INPUTS) or (
        "scripts/editor_smoke_test.py" in consumers(runtime_changes, runtime)
    )
    lanes["floor"] |= bool(changed & FLOOR_INPUTS)

    before_cli = tree(base, *CLI_PATHS) if cli_changes & {CLI_ENTRY, CLI_RESULT} else {}
    if cli_changes:
        # All commands build one parser. Include CLI invocations through scripts
        # as well as direct imports and pytest helper/plugin consumers.
        keys = {CLI_PROCESS, "mudplot.__main__"}
        wrappers = {p for key in keys for p in runtime.get(key, ())}
        keys.update(module_name(p) for p in wrappers)
        roots = {p for key in keys for p in imports.get(key, ())}
        tests.update(consumers(roots, imports) & available)
        tests.update(rust_tests & available)
        lanes["schema"] = True

    for path in changed if not broad else ():
        pp = PurePosixPath(path)
        stem = pp.stem
        direct_tests: set[str] = set()
        if path.endswith(".py") and not path.startswith("tests/"):
            # Exact module imports catch cross-domain consumers even when the
            # feature table names a different family. Examples also feed
            # other examples, dashboard routes and standalone check commands.
            affected = {path}
            if path.startswith("examples/"):
                affected = consumers(affected, runtime)
                if "scripts/render_docs_demo.py" in affected:
                    lanes["schema"] = True
                    add(SCHEMA_TESTS)
                lanes["rust"] |= "scripts/rust_editor_smoke_test.py" in affected
            direct = {
                test
                for source in affected
                for test in imports.get(module_name(source), ())
            }
            direct_tests = consumers(direct, imports) & available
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
            seen = consumers({path}, imports)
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
        elif (
            path in DOC_NODES
            or path.startswith("docs/images/plots/")
            or (
                path.startswith("docs/images/")
                and pp.suffix in {".png", ".svg", ".pdf", ".json", ".jpg"}
            )
        ):
            request_nodes(*DOC_NODES.get(path, ()))
            # SDIST_FILES also builds image member names with comprehensions.
            # A removal can break that contract; a content-only edit cannot.
            lanes["package"] |= (
                path == "README.md"
                or path.startswith("docs/images/plots/")
                or (path in removed and path.startswith("docs/images/"))
            )
            lanes["schema"] |= path in {"docs/REFERENCE.md", "docs/PLOT_GALLERY.md"}
            if path.startswith("docs/images/") and path.endswith(".mplot.json"):
                request_nodes(DEMO_SPECS)  # recursive glob in test_schema_export
            elif pp.parent == PurePosixPath("docs/images") and pp.suffix == ".pdf":
                request_nodes(
                    ("schema_export", "test_demo_pdfs_omit_volatile_timestamps")
                )
        elif path in {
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
        elif path.endswith(".md") or (
            path.startswith("docs/review_evidence/")
            and pp.suffix in {".png", ".svg", ".pdf", ".json", ".jpg"}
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
        elif path.startswith("examples/paper_handoff/"):
            add("bundle_handoff")
            lanes["package"] = True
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
        elif path in {CLI_ENTRY, CLI_RESULT} and not _local_cli_change(
            path, before_cli, files
        ):
            tests.update(available)
        elif path == CLI_ENTRY:
            if "tests/test_terminal_view.py" not in available:
                tests.update(available)
            else:
                add(CLI_VIEW_TESTS)
        elif path == CLI_VIEW and (
            path not in files or "tests/test_terminal_view.py" not in available
        ):
            tests.update(available)
        elif path.startswith("mudplot/") and path.endswith(".py"):
            if stem in {"schema", "docs", "capabilities"}:
                lanes["schema"] = True
            # These drive a regression smoke example and the Rust swarm forms.
            lanes["rust"] |= stem.startswith(("_regression", "_swarm"))
            for modules, test_stems in DOMAINS:
                if stem in modules.split():
                    add(test_stems)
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

    # A stale node may have moved to another module. Run the surviving suite
    # rather than silently dropping it or handing pytest an obsolete node ID.
    nodes = []
    for module, functions in requested.items():
        if module not in available:
            tests.update(available)
            break
        mode, oid = files[module]
        if not mode.startswith(b"100"):
            raise ValueError(f"refusing non-regular selected path: {module!r}")
        body = ast.parse(git("cat-file", "blob", oid.decode()), filename=module).body
        if not functions <= {
            fn.name
            for fn in body
            if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
        }:
            tests.update(available)
            break
        if module not in tests:
            nodes.extend(f"{module}::{fn}" for fn in functions)
    if tests == available:
        nodes.clear()
    selected_modules = tests | requested.keys()
    lanes["browser"] |= bool(selected_modules & rust_tests) or any(
        p.endswith("browser.py") for p in selected_modules
    )
    lanes["tex"] |= bool(selected_modules & names(TEX_TESTS))
    for path in chain(tests, lint):
        if not files[path][0].startswith(b"100"):
            raise ValueError(f"refusing non-regular selected path: {path!r}")
    if any("::" in p for p in tests):
        raise ValueError("pytest node IDs are ambiguous for test paths containing '::'")
    return {
        "tests": sorted(tests),
        "nodes": sorted(nodes),
        "lint": sorted(lint),
        **lanes,
    }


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
