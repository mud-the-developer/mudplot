# /// script
# requires-python = ">=3.11"
# dependencies = ["pip-audit==2.10.1"]
# ///
"""Audit every committed Python dependency lock for known vulnerabilities."""

from __future__ import annotations

import subprocess
import sys
import tempfile
import tomllib
from datetime import UTC, date, datetime
from itertools import chain
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MINIMUM_SCRIPT = ROOT / "scripts" / "check_minimum_versions.py"
AUDIT_SCRIPT = Path(__file__).resolve()

# Temporary exception: no fixed Pillow is released. The advisory
# (GHSA-rr9w-vmjp-9cg9) is a crash in ImageMath integer division or modulo, which
# mudplot's own code does not use. This applies to every workflow running this
# script, including releases. Remove it once the locks pin a fixed Pillow; from
# the expiry date (UTC) the audit fails again.
EXCEPTED_PIN = ("pillow", "13.0.0")
EXCEPTED_ADVISORY = "CVE-2026-137940"
EXCEPTION_EXPIRES = date(2027, 1, 15)


def _today() -> date:
    return datetime.now(UTC).date()


def _audit_lock(lock: Path) -> None:
    # pip-audit evaluates requirement markers on this host and rejects two
    # versions of one name in a requirements file. Audit every exported pin
    # unconditionally, separating alternative versions into different batches.
    with lock.open("rb") as stream:
        packages = tomllib.load(stream)["packages"]
    if not packages:
        raise ValueError(f"{lock.name}: no packages to audit")
    exception_active = _today() < EXCEPTION_EXPIRES
    excepted: list[str] = []
    batches: list[dict[str, str]] = []
    for package in packages:
        name = package["name"]
        artifacts = chain(
            package.get("wheels", ()), (package["sdist"],) if "sdist" in package else ()
        )
        hashes = " ".join(f"--hash=sha256:{a['hashes']['sha256']}" for a in artifacts)
        if not hashes or not package.get("index") or not package.get("version"):
            raise ValueError(f"{lock.name}: {name} is not a pinned registry package")
        line = f"{name}=={package['version']} {hashes}\n"
        if exception_active and (name, package["version"]) == EXCEPTED_PIN:
            excepted.append(line)
            continue
        for batch in batches:
            if name not in batch:
                break
        else:
            batch = {}
            batches.append(batch)
        batch[name] = line

    # The excepted pin is audited alone so that no other package can match the
    # ignored advisory.
    audits: list[tuple[str, tuple[str, ...]]] = [
        ("".join(batch.values()), ()) for batch in batches
    ]
    audits.extend((line, ("--ignore-vuln", EXCEPTED_ADVISORY)) for line in excepted)

    requirements = lock.with_suffix(".txt")
    for pins, ignore in audits:
        if ignore:
            print(
                f"Ignoring {EXCEPTED_ADVISORY} for {'=='.join(EXCEPTED_PIN)} "
                f"before {EXCEPTION_EXPIRES} (UTC)",
                flush=True,
            )
        requirements.write_text(pins, encoding="utf-8")
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip_audit",
                "--require-hashes",
                "--disable-pip",
                "--strict",
                *ignore,
                "--requirement",
                str(requirements),
            ],
            cwd=ROOT,
            check=True,
        )


def main() -> int:
    exports = (
        ("root", "--all-extras", "--no-emit-project"),
        ("minimum", "--python", "3.11", "--script", str(MINIMUM_SCRIPT)),
        ("audit", "--script", str(AUDIT_SCRIPT)),
    )
    with tempfile.TemporaryDirectory() as directory:
        for name, *selection in exports:
            lock = Path(directory) / f"pylock.{name}.toml"
            print(f"Auditing {name} lock", flush=True)
            subprocess.run(
                [
                    "uv",
                    "export",
                    "--locked",
                    "--format",
                    "pylock.toml",
                    *selection,
                    "--output-file",
                    str(lock),
                ],
                cwd=ROOT,
                stdout=subprocess.DEVNULL,
                check=True,
            )
            _audit_lock(lock)
    print("Python dependency audits OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
