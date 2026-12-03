"""Translate a local impact plan into safe argv; paths never become Actions commands."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path

from scripts.check_required_test_paths import REQUIRED, audit_report

RUST_CONTROLS = "tests/test_rust_specialized_controls.py"


def flags(plan: dict) -> dict[str, bool]:
    tests = plan["tests"]
    keys = ("rust", "browser", "tex", "workflow", "audit")
    checks = {key: plan[key] for key in keys}
    checks["deps"] = bool(tests or plan["lint"] or plan["schema"] or plan["package"])
    checks["work"] = checks["deps"] or checks["workflow"] or checks["audit"]
    # These pytest consumers explicitly opt into the source Rust bridge fixture.
    checks["bridge"] = checks["browser"] and any(
        p == RUST_CONTROLS
        or "test_rust_specialized_controls" in Path(p).read_text(encoding="utf-8")
        for p in tests
    )
    # The Rust job runs this file itself unless this strict Python run owns it.
    checks["rust_controls"] = checks["bridge"] and RUST_CONTROLS in tests
    checks["adapters"] = "tests/test_review_table_formats.py" in tests
    return checks


def required_profiles(plan: dict) -> list[str]:
    # Never append unrelated canaries. If their file is selected, require that
    # the relevant cases really passed instead of silently skipping a tool.
    profiles = []
    if plan["browser"]:
        profiles.append("browser")
    if plan["tex"]:
        profiles.extend(("minimum", "tex"))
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
    if tests := plan["tests"]:
        print(f"Running {len(tests)} selected pytest files", flush=True)
        run("pytest", "-q", "--durations=10", f"--junitxml={report}", "--", *tests)
        for profile in required_profiles(plan):
            result = audit_report(report, profile)
            if not result["ok"]:
                raise SystemExit(f"Failed {profile} check: {result['required']}")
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
