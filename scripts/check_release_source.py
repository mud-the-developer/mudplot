"""Admit the release tag for a GitHub Actions checkout; print its object ID."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from urllib.parse import quote


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


def _github(path: str) -> dict:
    return json.loads(subprocess.check_output(["gh", "api", path], text=True))


def check_source(
    repository: str, ref: str, event_sha: str, built_tag_sha: str | None = None
) -> str:
    if not ref.startswith("refs/tags/v"):
        raise ValueError("release source must be a version tag")
    local_tag_sha = _git("show-ref", "--verify", "--hash", ref)
    checkout_sha = _git("rev-parse", "HEAD")
    if checkout_sha != event_sha:
        raise ValueError("checkout must match the release event commit")

    api = f"repos/{repository}/git"
    ref_path = quote(ref.removeprefix("refs/"))
    remote = _github(f"{api}/ref/{ref_path}")["object"]
    if remote["type"] != "tag":
        raise ValueError("release tag must be annotated")
    if remote["sha"] != local_tag_sha or (
        built_tag_sha is not None and local_tag_sha != built_tag_sha
    ):
        raise ValueError("release tag object changed after checkout or build")
    tag = _github(f"{api}/tags/{local_tag_sha}")
    target = tag["object"]
    if target["type"] != "commit" or target["sha"] != checkout_sha:
        raise ValueError("release tag must directly target the checked-out commit")

    verification = tag["verification"]
    if verification["verified"] is not True and not (
        verification["verified"] is False
        and verification["reason"] == "unsigned"
        and verification["signature"] is None
        and not _git("for-each-ref", "--format=%(contents:signature)", ref)
    ):
        raise ValueError("release tag signature is not GitHub-verified")

    # checkout fetches the official origin's main, including full history.
    ancestor = subprocess.run(
        [
            "git",
            "merge-base",
            "--is-ancestor",
            checkout_sha,
            "refs/remotes/origin/main",
        ],
        check=False,
    )
    if ancestor.returncode != 0:
        raise ValueError("release commit must be reachable from origin/main")
    return local_tag_sha


if __name__ == "__main__":
    try:
        print(
            check_source(
                os.environ["GITHUB_REPOSITORY"],
                os.environ["GITHUB_REF"],
                os.environ["GITHUB_SHA"],
                os.environ.get("BUILT_TAG_SHA"),
            )
        )
    except (ValueError, subprocess.CalledProcessError) as error:
        sys.exit(f"error: {error}")
