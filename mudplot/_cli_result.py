"""Machine contract for operational CLI commands; no renderer dependencies."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from typing import NoReturn

RESULT_SCHEMA = "mudplot.cli-result/1"
# Capability discovery describes archives without importing their reader or writer.
PLAN_SCHEMA = "mudplot.bundle-plan/1"
MANIFEST_SCHEMA = "mudplot.bundle-manifest/1"
FORMATS = ("png", "pdf", "svg", "pgf")
_CREATE_ROLES = {
    "line": "x: predictor, y: response",
    "scatter": "x: horizontal position, y: vertical position",
    "bar": "x: category, y: supplied height",
    "barh": "x: supplied width, y: category",
    "hist": "x: observations; omit y",
    "box": "x: observations; or x: category, y: observations",
    "interval": (
        "x: category or position, y: estimate; or x: estimate, y: category; "
        "lower/upper: bounds"
    ),
}
KINDS = tuple(_CREATE_ROLES)


def cli_capabilities() -> dict:
    from ._cli_view import HEIGHT, VIEW_MODES, WIDTH
    from ._layout import LAYOUT_POLICIES
    from .theme import AVAILABLE_STROKES, AVAILABLE_STYLES

    return {
        "result_schema": RESULT_SCHEMA,
        "table_formats": ["csv", "tsv", "json"],
        "create_kinds": list(KINDS),
        "create_roles": dict(_CREATE_ROLES),
        "create_styles": list(AVAILABLE_STYLES),
        "create_strokes": list(AVAILABLE_STROKES),
        "layout_policies": list(LAYOUT_POLICIES),
        "scoped_capabilities": True,
        "apply_array": True,
        "strict_fields": True,
        "strict_fields_default": True,
        "figure_bundle": {
            "plan_schema": PLAN_SCHEMA,
            "manifest_schema": MANIFEST_SCHEMA,
            "formats": list(FORMATS),
            "operations": ["build", "verify"],
            "editable_sources_default": False,
            "bibliography_included_default": False,
        },
        "view_modes": list(VIEW_MODES),
        "view_options": {
            "browse": {"platform": "posix", "requires_tty": True},
            "width": {"unit": "columns", "min": WIDTH[0], "max": WIDTH[1]},
            "height": {"unit": "plot rows", "min": HEIGHT[0], "max": HEIGHT[1]},
        },
        "json_commands": [
            "inspect",
            "create",
            "apply",
            "validate",
            "lint",
            "render",
            "migrate",
            "bundle",
        ],
        "machine_exit": {"ok": 0, "invalid": 1, "error": 2},
        "lint_report": (
            "ok, issues, measurements; inspect warnings and measured fields "
            "even on exit 0"
        ),
    }


class CliProblem(ValueError):
    def __init__(
        self,
        code: str,
        message: str,
        *,
        location: dict | None = None,
        invalid: bool = False,
    ):
        super().__init__(message)
        self.code = code
        self.location = location or {}
        self.invalid = invalid


class _MachineParser(argparse.ArgumentParser):
    def error(self, message: str) -> NoReturn:
        raise CliProblem("usage", message)


def json_result(command: str, status: str, **fields) -> int:
    print(
        json.dumps(
            {"schema": RESULT_SCHEMA, "command": command, "status": status, **fields},
            allow_nan=False,
        )
    )
    return {"ok": 0, "invalid": 1, "error": 2}[status]


def distinct_output(output: str | Path, *inputs: str | Path) -> None:
    """Reject alternate spellings, symlinks and existing hard links to inputs."""
    target = Path(output).resolve()
    for source in inputs:
        source = Path(source).resolve()
        if target == source or (
            target.exists() and source.exists() and os.path.samefile(target, source)
        ):
            raise CliProblem(
                "output-is-input", "output must be a different file from every input"
            )


def machine_failure(command: str, exc: Exception) -> int:
    from .io import _InvalidSpecError
    from .spec import _UnknownFieldError
    from .validate import InvalidSpecError

    if isinstance(exc, InvalidSpecError):
        found = [{"code": "invalid-spec", "message": issue} for issue in exc.issues]
        return json_result(command, "invalid", findings=found)
    if isinstance(exc, CliProblem):
        code, invalid, location = exc.code, exc.invalid, exc.location
    elif isinstance(exc, _UnknownFieldError):
        code, invalid, location = "unknown-field", True, {"field": exc.path}
    elif isinstance(exc, _InvalidSpecError):
        code, invalid, location = "invalid-spec", True, {}
    elif isinstance(exc, FileNotFoundError):
        code, invalid, location = "file-not-found", False, {}
    elif isinstance(exc, PermissionError):
        code, invalid, location = "permission", False, {}
    elif isinstance(exc, ImportError) or isinstance(exc.__cause__, ImportError):
        code, invalid, location = "dependency-missing", False, {}
    elif isinstance(exc, OSError):
        code, invalid, location = "io", False, {}
    else:
        code, invalid, location = "execution", False, {}
    problem = {"code": code, "message": str(exc), "location": location}
    if invalid:
        return json_result(command, "invalid", findings=[problem])
    return json_result(command, "error", error=problem)
