"""Load/save a FigureSpec as JSON (the ``.mplot.json`` format).

The on-disk schema is intentionally plain JSON so the Rust (serde) frontend
can read and write the exact same files.
"""

from __future__ import annotations

import contextlib
import json
import math
import os
import secrets
import shutil
import stat
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

from .spec import FigureSpec, _UnknownFieldError

__all__ = ["from_json", "load_spec", "save_spec", "to_json"]

_RESERVED_JSON_KEY = "$serde_json::private::Number"


class _InvalidSpecError(ValueError):
    """The submitted bytes could not be decoded as a FigureSpec."""


class _JsonValueError(ValueError):
    """Names where a value cannot be saved; the path is built while unwinding."""

    def __init__(self, problem: str):
        super().__init__(problem)
        self.parts: list[str] = []

    def __str__(self) -> str:
        path = "".join(reversed(self.parts)).removeprefix(".")
        return f"{self.args[0]} (at {path})" if path else self.args[0]


def _reject_json_constant(value: str) -> None:
    raise ValueError(f"non-standard JSON constant {value!r}")


def _reject_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result = {}
    for key, value in pairs:
        if key == _RESERVED_JSON_KEY:
            raise ValueError(f"JSON object key {key!r} is reserved")
        if key in result:
            raise ValueError(f"duplicate JSON object key {key!r}")
        result[key] = value
    return result


def _validate_json_value(value: Any) -> None:
    if value is None or type(value) in (bool, int):
        return
    if isinstance(value, float):
        if not math.isfinite(value):
            raise _JsonValueError("JSON numbers must be finite")
        return
    if isinstance(value, str):
        if any("\ud800" <= char <= "\udfff" for char in value):
            raise _JsonValueError("JSON strings must not contain lone surrogates")
        return
    if isinstance(value, list):
        for index, item in enumerate(value):
            try:
                _validate_json_value(item)
            except _JsonValueError as error:
                error.parts.append(f"[{index}]")
                raise
        return
    if isinstance(value, dict):
        for key, item in value.items():
            if not isinstance(key, str):
                raise _JsonValueError("JSON object keys must be strings")
            if key == _RESERVED_JSON_KEY:
                # ponytail: use a custom Rust JSON AST if this key is ever needed.
                raise _JsonValueError(f"JSON object key {key!r} is reserved")
            _validate_json_value(key)
            try:
                _validate_json_value(item)
            except _JsonValueError as error:
                plain = key.isascii() and key.isidentifier()
                error.parts.append(f".{key}" if plain else f"[{json.dumps(key)}]")
                raise
        return
    raise _JsonValueError(f"{type(value).__name__} is not a JSON value")


def _loads_json(text: str, *, parse_float: Callable[[str], float] | None = None) -> Any:
    try:
        value = json.loads(
            text,
            parse_float=parse_float,
            parse_constant=_reject_json_constant,
            object_pairs_hook=_reject_duplicate_keys,
        )
        _validate_json_value(value)
        return value
    except (json.JSONDecodeError, ValueError, RecursionError) as error:
        raise ValueError(f"invalid JSON: {error}") from error


def to_json(
    spec: FigureSpec, *, indent: int | None = 2, sort_keys: bool = False
) -> str:
    value = spec.to_dict()
    _validate_json_value(value)
    return json.dumps(
        value,
        indent=indent,
        ensure_ascii=False,
        allow_nan=False,
        sort_keys=sort_keys,
    )


def from_json(text: str, *, strict_fields: bool = True) -> FigureSpec:
    """Decode a saved spec; ``strict_fields=False`` uses legacy reader rules."""
    try:
        return FigureSpec.from_dict(_loads_json(text), strict_fields=strict_fields)
    except _UnknownFieldError:
        raise
    except (TypeError, ValueError, RecursionError) as e:
        raise _InvalidSpecError(f"invalid FigureSpec JSON: {e}") from e


@contextlib.contextmanager
def _atomic_destination(path: str | Path) -> Iterator[Path]:
    destination = Path(path)
    if destination.is_symlink():
        destination = destination.resolve()
    temporary = destination.with_name(f".mudplot-write-{secrets.token_hex(16)}.tmp")
    mode = stat.S_IMODE(destination.stat().st_mode) if destination.exists() else None
    # Claim before cleanup scope: a collision must leave the other entry untouched.
    temporary.touch(exist_ok=False)
    try:
        if os.name != "nt":
            if mode is None:
                mode = stat.S_IMODE(temporary.stat().st_mode)
            temporary.chmod(0o600)
        yield temporary
        with temporary.open("rb+") as handle:
            # Windows read-only is a replacement barrier, not a POSIX mode to copy.
            if mode is not None and os.name != "nt":
                temporary.chmod(mode)
            os.fsync(handle.fileno())
        os.replace(temporary, destination)
    except BaseException:
        with contextlib.suppress(OSError):
            temporary.unlink()
        raise


def _publish_bundle(files: list[Path], directory: Path) -> None:
    """Publish staged files in order, rolling back errors without renaming assets.

    This is not a multi-file transaction for concurrent readers or process kills.
    """
    jobs = [(source, (directory / source.name).resolve()) for source in files]
    if len({target for _, target in jobs}) != len(jobs):
        raise ValueError("bundle destinations must resolve to distinct files")
    backups: dict[Path, Path | None] = {}
    attempted: list[Path] = []
    retained: set[Path] = set()
    try:
        for _, target in jobs:
            if target.exists():
                backup = target.with_name(
                    f".mudplot-backup-{secrets.token_hex(16)}.bak"
                )
                backup.touch(mode=0o600, exist_ok=False)
                backups[target] = backup
                shutil.copy2(target, backup)
            else:
                backups[target] = None
        for source, target in jobs:
            # Journal first: cancellation can arrive immediately after os.replace.
            attempted.append(target)
            with _atomic_destination(target) as temporary:
                shutil.copyfile(source, temporary)
    except BaseException as error:
        for target in reversed(attempted):
            backup = backups[target]
            try:
                if backup is None:
                    target.unlink(missing_ok=True)
                else:
                    os.replace(backup, target)
            except BaseException as rollback_error:
                if backup is not None:
                    retained.add(backup)
                error.add_note(
                    f"Could not restore {target}; recovery backup: {backup}. "
                    f"Rollback error: {rollback_error}"
                )
        raise
    finally:
        for backup in backups.values():
            if backup is not None and backup not in retained:
                with contextlib.suppress(OSError):
                    backup.unlink(missing_ok=True)


def _atomic_write_text(path: str | Path, text: str) -> None:
    with (
        _atomic_destination(path) as temporary,
        temporary.open("w", encoding="utf-8", newline="\n") as handle,
    ):
        handle.write(text)


def save_spec(spec: FigureSpec, path: str | Path) -> None:
    _atomic_write_text(path, to_json(spec))


def load_spec(path: str | Path, *, strict_fields: bool = True) -> FigureSpec:
    """Read a saved spec; ``strict_fields=False`` uses legacy reader rules."""
    try:
        text = Path(path).read_text(encoding="utf-8")
    except UnicodeDecodeError as e:
        raise _InvalidSpecError("invalid FigureSpec JSON: expected UTF-8") from e
    return from_json(text, strict_fields=strict_fields)
