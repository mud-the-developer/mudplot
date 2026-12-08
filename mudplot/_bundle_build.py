"""Preflight figure plans and stage private paper handoff archives."""

from __future__ import annotations

import hashlib
import io
import os
import platform
import re
import shutil
import stat
from collections import deque
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath
from tempfile import TemporaryDirectory
from typing import Any, BinaryIO, cast

from ._bundle_format import (
    _BIBLIOGRAPHY,
    _CHUNK,
    _check_count,
    _check_size,
    _check_total,
    _source_read_bound,
    _spec_member_name,
    check_formats,
    check_id,
    spec_record,
    write_archive,
)
from ._cli_result import MANIFEST_SCHEMA, PLAN_SCHEMA, CliProblem, distinct_output
from ._lint import LintIssue, _check_bib
from ._mpl_context import matplotlib_context
from .bib import ReferenceCatalog
from .io import _atomic_destination, _loads_json, from_json
from .spec import FigureSpec, _UnknownFieldError
from .theme import journal_overrides
from .validate import assert_valid

_PREAMBLE_COMMENT = b"%% Matplotlib used the following preamble"
_ABSOLUTE_PATH = re.compile(rb"[{\[= \t](?:/[^\s}\]]|[A-Za-z]:[/\\]|\\\\[^\s\\]+\\)")
_MIN_MANIFEST_SIZE = 1  # The required JSON manifest cannot be empty.


@dataclass(frozen=True)
class _SourceInput:
    path: Path
    size: int


@dataclass(frozen=True)
class _FigureInput:
    id: str
    formats: list[str]
    spec: _SourceInput


def _invalid_plan(message: str, **location: str | int) -> CliProblem:
    return CliProblem("invalid-plan", message, location=location, invalid=True)


def _io_problem(exc: OSError, message: str, **location: str) -> CliProblem:
    if isinstance(exc, FileNotFoundError):
        code = "file-not-found"
    elif isinstance(exc, PermissionError):
        code = "permission"
    else:
        code = "io"
    return CliProblem(code, f"{message}: {exc}", location=location)


def _add_source(
    path: Path, seen: dict[tuple[int, int], str], label: str, **location: str
) -> int:
    try:
        info = path.stat()
    except OSError as exc:
        raise _io_problem(exc, label, **location) from exc
    if not stat.S_ISREG(info.st_mode):
        raise _invalid_plan(f"{label} must be a regular file", **location)
    identity = (info.st_dev, info.st_ino)
    if identity in seen:
        raise _invalid_plan(f"{label} aliases {seen[identity]}", **location)
    seen[identity] = label
    return info.st_size


def _source_path(root: Path, value: object, label: str, **location: str) -> Path:
    problem = f"{label} must be a relative path inside the plan directory"
    if not isinstance(value, str) or not value or "\0" in value:
        raise _invalid_plan(problem, **location)
    relative = Path(value)
    if relative.anchor or PureWindowsPath(value).anchor:
        raise _invalid_plan(problem, **location)
    source = root
    parts = deque(relative.parts)
    links = 0
    while parts:
        part = parts.popleft()
        if part == "..":
            if source == root:
                raise _invalid_plan(problem, **location)
            source = source.parent
            continue
        if os.name == "nt" and (part.endswith((" ", ".")) or ":" in part):
            # Win32 can normalize these differently than pathlib does.
            raise _invalid_plan(problem, **location)
        candidate = source / part
        try:
            info = candidate.lstat()
            is_link = stat.S_ISLNK(info.st_mode) or (
                os.name == "nt"
                and getattr(info, "st_reparse_tag", None)
                == stat.IO_REPARSE_TAG_MOUNT_POINT
            )
            target = candidate.readlink() if is_link else None
        except OSError as exc:
            raise _io_problem(exc, label, **location) from exc
        if target is not None:
            links += 1
            if links > 40:
                raise _invalid_plan(f"{label} has too many symlink levels", **location)
            if os.name == "nt":
                # Windows readlink can return an extended Win32 path.
                name = str(target)
                if name.startswith("\\\\?\\UNC\\"):
                    target = Path("\\\\" + name[8:])
                elif name.startswith("\\\\?\\"):
                    target = Path(name[4:])
            if target.anchor:
                if not target.is_relative_to(root):
                    raise _invalid_plan(problem, **location)
                source, target = root, target.relative_to(root)
            parts.extendleft(reversed(target.parts))
            continue
        if parts and not stat.S_ISDIR(info.st_mode):
            raise _invalid_plan(f"{label} has a non-directory component", **location)
        source = candidate
    return source


def _load_plan(plan: Path) -> tuple[list[_FigureInput], _SourceInput | None]:
    seen: dict[tuple[int, int], str] = {}
    root = plan.parent.resolve()
    _add_source(plan, seen, "bundle plan")
    raw = _snapshot(plan, "bundle plan")
    try:
        value = _loads_json(raw.decode("utf-8"))
    except ValueError as exc:
        raise _invalid_plan(f"invalid bundle plan: {exc}") from exc
    required = {"schema", "figures"}
    if not isinstance(value, dict) or not (
        required <= value.keys() <= required | {"bibliography"}
    ):
        raise _invalid_plan(
            "bundle plan requires schema and figures, with optional bibliography"
        )
    if value["schema"] != PLAN_SCHEMA:
        raise _invalid_plan(
            f"bundle plan schema must be {PLAN_SCHEMA!r}", field="schema"
        )
    rows = value["figures"]
    if not isinstance(rows, list) or not rows:
        raise _invalid_plan(
            "bundle plan figures must be a non-empty array", field="figures"
        )

    figures = []
    ids = set()
    for index, row in enumerate(rows):
        if not isinstance(row, dict) or row.keys() != {"id", "formats", "spec"}:
            raise _invalid_plan(
                f"figures[{index}] requires exactly id, formats and spec",
                figure_index=index,
            )
        try:
            ident = check_id(row["id"])
        except ValueError as exc:
            raise _invalid_plan(f"figures[{index}]: {exc}", figure_index=index) from exc
        if ident in ids:
            raise _invalid_plan(f"duplicate figure ID {ident!r}", figure_id=ident)
        ids.add(ident)
        try:
            formats = check_formats(row["formats"])
        except ValueError as exc:
            raise _invalid_plan(f"figure {ident!r}: {exc}", figure_id=ident) from exc
        label = f"figure {ident!r} spec"
        path = _source_path(root, row["spec"], label, figure_id=ident)
        size = _add_source(path, seen, label, figure_id=ident)
        figures.append(_FigureInput(ident, formats, _SourceInput(path, size)))

    bibliography = None
    if "bibliography" in value:
        path = _source_path(root, value["bibliography"], "bibliography")
        bibliography = _SourceInput(path, _add_source(path, seen, "bibliography"))
    return figures, bibliography


def _check_minimum_archive(
    figures: list[_FigureInput], bibliography: _SourceInput | None, include_specs: bool
) -> None:
    _check_count(
        1
        + sum(len(figure.formats) for figure in figures)
        + (len(figures) if include_specs else 0)
        + (bibliography is not None)
    )
    total = _MIN_MANIFEST_SIZE
    if include_specs:
        for figure in figures:
            _check_size(_spec_member_name(figure.id), figure.spec.size)
            total += figure.spec.size
    if bibliography is not None:
        _check_size(_BIBLIOGRAPHY, bibliography.size)
        total += bibliography.size
    _check_total(total)


def _read_bounded(source: BinaryIO, bound: int, size_hint: int) -> bytes:
    raw = source.read(min(bound, _CHUNK, size_hint + 1))
    if not raw or len(raw) == bound or not (extra := source.read(1)):
        return raw
    with io.BytesIO() as buffer:
        buffer.write(raw)
        buffer.write(extra)
        while (remaining := bound - buffer.tell()) and (
            chunk := source.read(min(_CHUNK, remaining))
        ):
            buffer.write(chunk)
        return buffer.getvalue()


def _snapshot(
    path: Path,
    label: str,
    *,
    bound: int | None = None,
    size_hint: int = 0,
    **location: str,
) -> bytes:
    try:
        if bound is None:
            return path.read_bytes()
        with path.open("rb", buffering=0) as source:
            return _read_bounded(source, bound, size_hint)
    except OSError as exc:
        raise _io_problem(exc, label, **location) from exc


@dataclass
class _SourceBudget:
    # Only count bytes actually read, not the plan's earlier metadata sizes.
    total: int = _MIN_MANIFEST_SIZE

    def snapshot(
        self, source: _SourceInput, label: str, member: str | None, **location: str
    ) -> bytes:
        bound = _source_read_bound(member, self.total) if member is not None else None
        raw = _snapshot(
            source.path,
            label,
            bound=bound,
            size_hint=source.size,
            **location,
        )
        if member is not None:
            _check_size(member, len(raw))
            self.total += len(raw)
            _check_total(self.total)
        return raw


def _parse_bibliography(raw: bytes) -> ReferenceCatalog:
    try:
        return ReferenceCatalog.from_bib_text(raw.decode("utf-8"))
    except ValueError as exc:
        raise CliProblem(
            "invalid-bibliography", f"invalid bibliography: {exc}", invalid=True
        ) from exc


def _bib_problem(issue: LintIssue, ident: str | None = None) -> CliProblem:
    location: dict[str, str | int] = {}
    prefix = ""
    if ident is not None:
        prefix = f"figure {ident!r}, "
        location["figure_id"] = ident
    for key in ("panel", "layer", "group"):
        value = getattr(issue, key)
        if value is not None:
            location[key] = value
    return CliProblem(
        issue.code, prefix + issue.message, location=location, invalid=True
    )


def _preflight(
    figures: list[_FigureInput],
    catalog: ReferenceCatalog | None,
    root: Path,
    include_specs: bool,
    roles: dict[str, str],
    budget: _SourceBudget,
) -> list[tuple[FigureSpec, dict]]:
    prepared = []
    unlocated_bib_issue = None
    for source in figures:
        ident = source.id
        member = _spec_member_name(ident) if include_specs else None
        raw = budget.snapshot(
            source.spec, f"figure {ident!r} spec", member, figure_id=ident
        )
        try:
            spec = from_json(raw.decode("utf-8"), strict_fields=True)
            assert_valid(spec)
            record = spec_record(spec, raw)
        except _UnknownFieldError as exc:
            raise CliProblem(
                "unknown-field",
                f"figure {ident!r}: {exc}",
                location={"figure_id": ident, "field": exc.path},
                invalid=True,
            ) from exc
        except (TypeError, ValueError, OverflowError, RecursionError) as exc:
            raise CliProblem(
                "invalid-spec",
                f"figure {ident!r}: {exc}",
                location={"figure_id": ident},
                invalid=True,
            ) from exc
        if catalog is not None:
            issues: list[LintIssue] = []
            _check_bib(spec, catalog, issues, slots={})
            for issue in issues:
                if issue.panel is not None:
                    raise _bib_problem(issue, ident)
                # A duplicate unused here may be cited in a later figure.
                if unlocated_bib_issue is None:
                    unlocated_bib_issue = issue
        figure_dir = root / "figures" / ident
        figure_dir.mkdir(parents=True)
        if member is not None:
            (root / member).write_bytes(raw)
            roles[member] = "spec"
        prepared.append((spec, {"id": ident, "formats": source.formats, **record}))
    if unlocated_bib_issue is not None:
        raise _bib_problem(unlocated_bib_issue)
    return prepared


def _environment() -> dict:
    import matplotlib
    import numpy
    from PIL import __version__ as pillow_version

    from . import __version__

    return {
        "python": platform.python_version(),
        "system": platform.system(),
        "machine": platform.machine(),
        "mudplot": __version__,
        "versions": {
            "numpy": numpy.__version__,
            "matplotlib": matplotlib.__version__,
            "pillow": pillow_version,
        },
    }


def _primary_font_sha256(spec: FigureSpec, digests: dict[str, str]) -> str:
    import matplotlib
    from matplotlib.font_manager import FontProperties, findfont

    rc = {"font.family": spec.theme.font.family, **journal_overrides(spec.journal)}
    with matplotlib_context(), matplotlib.rc_context(cast(Any, rc)):
        path = findfont(FontProperties())
    if path not in digests:
        with open(path, "rb") as source:
            digests[path] = hashlib.file_digest(source, "sha256").hexdigest()
    return digests[path]


def _strip_pgf_preamble(path: Path) -> None:
    """Remove Matplotlib's debugging preamble comment only if it leaks paths."""
    with path.open("rb") as source:
        while (line := source.readline()).startswith(b"%%"):
            if line.rstrip(b"\r\n") == _PREAMBLE_COMMENT:
                break
        else:
            return
        before = source.tell() - len(line)
        has_path = False
        while (line := source.readline()).startswith(b"%%"):
            if not has_path and _ABSOLUTE_PATH.search(line):
                has_path = True
        if not has_path:
            return
        after = source.tell() - len(line)
    with (
        _atomic_destination(path) as clean,
        path.open("rb") as source,
        clean.open("wb") as out,
    ):
        out.write(source.read(before))
        source.seek(after)
        shutil.copyfileobj(source, out)


def _stage_render(
    spec: FigureSpec, ident: str, fmt: str, root: Path, roles: dict[str, str]
) -> None:
    from matplotlib import pyplot as plt

    from ._render import save

    figure_dir = root / "figures" / ident
    with TemporaryDirectory(dir=root, prefix=".render-") as directory:
        stage = Path(directory)
        target = stage / f"{ident}.{fmt}"
        label = f"figure {ident!r} ({fmt})"
        location = {"figure_id": ident, "format": fmt}
        tex_errors: tuple[type[Exception], ...] = ()
        if fmt == "pgf":
            from matplotlib.backends.backend_pgf import LatexError

            tex_errors = (LatexError,)
        try:
            with matplotlib_context():
                fig = save(spec, str(target))
                plt.close(fig)
        except OSError as exc:
            raise _io_problem(exc, label, **location) from exc
        except ImportError as exc:
            raise CliProblem(
                "dependency-missing", f"{label}: {exc}", location=location
            ) from exc
        except tex_errors as exc:
            # The full XeLaTeX transcript contains a local font preamble.
            reason = next(
                (line[2:] for line in str(exc).splitlines() if line.startswith("! ")),
                "TeX could not process the figure; check its packages and fonts.",
            )
            raise CliProblem(
                "render-failed", f"{label}: {reason}", location=location
            ) from exc
        except (RuntimeError, ValueError) as exc:
            raise CliProblem(
                "render-failed", f"{label}: {exc}", location=location
            ) from exc

        sidecar = re.compile(rf"{ident}-img(?:0|[1-9][0-9]*)\.png")
        files = {}
        for file in stage.iterdir():
            if file.is_symlink() or not file.is_file():
                role = None
            elif file == target:
                role = "output"
            elif fmt == "pgf" and sidecar.fullmatch(file.name):
                role = "pgf-sidecar"
            else:
                role = None
            if role is None:
                raise CliProblem(
                    "render-failed",
                    f"{label} emitted unexpected member {file.name!r}",
                    location=location,
                )
            files[file] = role
        if target not in files:
            raise CliProblem(
                "render-failed",
                f"{label} did not emit {target.name!r}",
                location=location,
            )
        if fmt == "pgf":
            _strip_pgf_preamble(target)
        for file, role in files.items():
            dest = figure_dir / file.name
            file.rename(dest)
            roles[dest.relative_to(root).as_posix()] = role


def build_bundle(
    plan: Path, output: Path, *, include_specs: bool = False, include_bib: bool = False
) -> dict:
    """Build a handoff ZIP, leaving the destination untouched on failure."""
    figures, bibliography = _load_plan(plan)
    if include_bib and bibliography is None:
        raise _invalid_plan("--include-bib requires a bibliography in the bundle plan")
    inputs = [plan, *(figure.spec.path for figure in figures)]
    if bibliography is not None:
        inputs.append(bibliography.path)
    distinct_output(output, *inputs)
    _check_minimum_archive(
        figures, bibliography if include_bib else None, include_specs
    )
    budget = _SourceBudget()

    # Clean all scratch files before committing the output replacement.
    with (
        ExitStack() as commit,
        TemporaryDirectory(prefix="mudplot-bundle-") as directory,
    ):
        root = Path(directory)
        roles: dict[str, str] = {}
        catalog = bib_record = None
        if bibliography is not None:
            member = _BIBLIOGRAPHY if include_bib else None
            raw = budget.snapshot(bibliography, "bibliography", member)
            catalog = _parse_bibliography(raw)
            bib_record = {
                "sha256": hashlib.sha256(raw).hexdigest(),
                "included": include_bib,
            }
            if member is not None:
                (root / member).write_bytes(raw)
                roles[member] = "bibliography"
            del raw
        prepared = _preflight(figures, catalog, root, include_specs, roles, budget)
        environment = _environment()
        digests: dict[str, str] = {}
        manifest = {
            "schema": MANIFEST_SCHEMA,
            "environment": environment,
            "figures": [],
            "bibliography": bib_record,
            "include_specs": include_specs,
        }
        for spec, record in prepared:
            ident = record["id"]
            try:
                record["primary_font_sha256"] = _primary_font_sha256(spec, digests)
            except OSError as exc:
                raise _io_problem(
                    exc, f"figure {ident!r} primary font", figure_id=ident
                ) from exc
            for fmt in record["formats"]:
                _stage_render(spec, ident, fmt, root, roles)
            manifest["figures"].append(record)
        destination = commit.enter_context(_atomic_destination(output))
        write_archive(destination, root, manifest, roles)
    return manifest
