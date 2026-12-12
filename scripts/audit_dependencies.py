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
from itertools import chain
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MINIMUM_SCRIPT = ROOT / "scripts" / "check_minimum_versions.py"
AUDIT_SCRIPT = Path(__file__).resolve()


def _audit_lock(lock: Path) -> None:
    # pip-audit evaluates requirement markers on this host and rejects two
    # versions of one name in a requirements file. Audit every exported pin
    # unconditionally, separating alternative versions into different batches.
    with lock.open("rb") as stream:
        packages = tomllib.load(stream)["packages"]
    if not packages:
        raise ValueError(f"{lock.name}: no packages to audit")
    batches: list[dict[str, str]] = []
    for package in packages:
        name = package["name"]
        artifacts = chain(
            package.get("wheels", ()), (package["sdist"],) if "sdist" in package else ()
        )
        hashes = " ".join(f"--hash=sha256:{a['hashes']['sha256']}" for a in artifacts)
        if not hashes or not package.get("index") or not package.get("version"):
            raise ValueError(f"{lock.name}: {name} is not a pinned registry package")
        for batch in batches:
            if name not in batch:
                break
        else:
            batch = {}
            batches.append(batch)
        batch[name] = f"{name}=={package['version']} {hashes}\n"

    requirements = lock.with_suffix(".txt")
    for batch in batches:
        requirements.write_text("".join(batch.values()), encoding="utf-8")
        subprocess.run(
            [
                sys.executable,
                "-m",
                "pip_audit",
                "--require-hashes",
                "--disable-pip",
                "--strict",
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
