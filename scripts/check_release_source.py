"""Admit the release tag for a GitHub Actions checkout; print its object ID."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from urllib.parse import quote

MAIN_CI_JOBS = {
    "lint-and-test (3.11)",
    "lint-and-test (3.12)",
    "minimum-render",
    "rust-editor (ubuntu-latest)",
    "rust-editor (windows-latest)",
}


def _git(*args: str) -> str:
    return subprocess.check_output(["git", *args], text=True).strip()


def _github(path: str) -> dict:
    return json.loads(subprocess.check_output(["gh", "api", path], text=True))


def _github_items(path: str, field: str):
    pages = json.loads(
        subprocess.check_output(["gh", "api", "--paginate", "--slurp", path], text=True)
    )
    count = sum(len(page[field]) for page in pages)
    if not pages or any(page["total_count"] != count for page in pages):
        raise ValueError(f"incomplete GitHub {field} listing")
    for page in pages:
        yield from page[field]


def _check_main_ci(repository: str, sha: str) -> None:
    api = f"repos/{repository}/actions"
    # GitHub's search filters can omit a fresh run even after it succeeds.
    # Read the workflow's live listing, then match the exact source locally.
    runs = _github_items(f"{api}/workflows/ci.yml/runs?per_page=100", "workflow_runs")
    # REST's head_branch omits the ref namespace even for tag pushes.
    eligible = (
        run
        for run in runs
        if run["head_sha"] == sha
        and run["event"] == "push"
        and run["head_branch"] == "main"
        and run["path"] == ".github/workflows/ci.yml"
        and run["display_title"] == f"CI refs/heads/main @ {sha}"
        and run["repository"]["full_name"] == repository
        and (run["head_repository"] or {}).get("full_name") == repository
    )
    run = max(eligible, key=lambda r: r["run_number"], default=None)
    if run is None or (run["status"], run["conclusion"]) != ("completed", "success"):
        raise ValueError(f"no successful current main push CI run for {sha}")

    run_id, attempt = run["id"], run["run_attempt"]
    latest: dict[str, tuple[int, bool]] = {}
    # Re-running failed jobs reuses successes in this run. Never borrow a job
    # from another run or prefer an older success over a newer failure or skip.
    jobs = _github_items(f"{api}/runs/{run_id}/jobs?filter=all&per_page=100", "jobs")
    for job in jobs:
        name = job["name"]
        if name not in MAIN_CI_JOBS:
            continue
        n = job["run_attempt"]
        if job["run_id"] != run_id or job["head_sha"] != sha or not 1 <= n <= attempt:
            raise ValueError(f"unexpected main CI job identity for {name}")
        previous = latest.get(name)
        if previous is not None and n == previous[0]:
            raise ValueError(f"ambiguous main CI job: {name}")
        if previous is None or n > previous[0]:
            passed = job["status"] == "completed" and job["conclusion"] == "success"
            latest[name] = n, passed
    failed = MAIN_CI_JOBS - {name for name, (_, ok) in latest.items() if ok}
    if failed:
        raise ValueError(
            "missing or unsuccessful main CI jobs: " + ", ".join(sorted(failed))
        )
    current = _github(f"{api}/runs/{run_id}")
    if (current["run_attempt"], current["status"], current["conclusion"]) != (
        attempt,
        "completed",
        "success",
    ):
        raise ValueError("main CI run changed during release admission")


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
    _check_main_ci(repository, checkout_sha)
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
