"""Translate a local impact plan into safe argv; paths never become Actions commands."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from scripts.check_required_test_paths import REQUIRED, audit_report, require_nodes
from scripts.select_ci import RUST_TESTS, names

RUST_CONTROLS = names("rust_specialized_controls editor_forms_browser")
ADAPTER_TESTS = names(
    "review_missing_data review_table_formats review_temporal_precision"
)


def flags(plan: dict) -> dict[str, bool]:
    tests = set(plan["tests"]) | {node.split("::", 1)[0] for node in plan["nodes"]}
    keys = ("rust", "browser", "tex", "workflow", "audit", "floor", "editor")
    checks = {key: plan[key] for key in keys}
    checks["deps"] = bool(
        tests
        or plan["lint"]
        or plan["schema"]
        or plan["package"]
        or plan["floor"]
        or plan["editor"]
    )
    checks["work"] = checks["deps"] or checks["workflow"] or checks["audit"]
    # These pytest consumers explicitly opt into the source Rust bridge fixture.
    checks["bridge"] = bool(checks["browser"] and tests & names(RUST_TESTS))
    # The Rust job runs these files itself unless this strict Python run owns them.
    checks["rust_controls"] = checks["bridge"] and set(plan["tests"]) >= RUST_CONTROLS
    checks["adapters"] = not tests.isdisjoint(ADAPTER_TESTS)
    return checks


def required_profiles(plan: dict) -> list[str]:
    # Never append unrelated canaries. If their file is selected, require that
    # the relevant cases really passed instead of silently skipping a tool.
    profiles = []
    if plan["browser"]:
        profiles.append("browser")
    if plan["tex"]:
        profiles.extend(("minimum", "tex", "bundle"))
    return [
        profile
        for profile in profiles
        if all(f"tests/{module}.py" in plan["tests"] for module, _ in REQUIRED[profile])
    ]


def check(plan: dict, report: Path) -> None:
    def run(*args: str) -> None:
        subprocess.run([sys.executable, "-m", *args], check=True)

    if paths := plan["lint"]:
        run("ruff", "check", "--", *paths)
        run("ruff", "format", "--check", "--", *paths)
        roots = ("mudplot/", "dashboard/", "scripts/")
        typed = [p for p in paths if p.startswith(roots)]
        if typed:
            run("pyright", "--pythonpath", sys.executable, *typed)
    if selected := [*plan["tests"], *plan["nodes"]]:
        print(f"Running {len(selected)} selected pytest files or cases", flush=True)
        run("pytest", "-q", "--durations=10", f"--junitxml={report}", "--", *selected)
        if plan["nodes"]:
            require_nodes(report, plan["nodes"])
        for profile in required_profiles(plan):
            result = audit_report(report, profile)
            if not result["ok"]:
                raise SystemExit(f"Failed {profile} check: {result['required']}")
    if plan["editor"]:
        run("scripts.editor_smoke_test")
    if plan["schema"]:
        run("scripts.check_schema_sync")
    if plan["package"]:
        run("scripts.check_wheel", "--render")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("flags", "check"))
    parser.add_argument("plan", type=Path)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text(encoding="utf-8"))
    if args.command == "flags":
        print(json.dumps(flags(plan), separators=(",", ":")))
    else:
        check(plan, Path(os.environ["RUNNER_TEMP"]) / "affected-results.xml")


if __name__ == "__main__":
    main()
