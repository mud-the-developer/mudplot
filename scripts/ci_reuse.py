"""Decide ordinary main-push coverage, never release qualification.

The old five-job CI contract can establish a main baseline, never PR coverage.
Only GitHub's run/job metadata and immutable Git objects are evidence. No PR
checkout, artifacts, branch lookup or mutable PR merge ref is needed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
from collections.abc import Callable
from datetime import datetime
from http.client import HTTPException, HTTPSConnection
from typing import Any

Get = Callable[[str], Any]
WORKFLOW = "actions/workflows/ci.yml/runs"
PAGE = 100
# Frozen migration signature, independent of future release qualification jobs.
LEGACY_MAIN_JOBS = frozenset(
    {
        "lint-and-test (3.11)",
        "lint-and-test (3.12)",
        "minimum-render",
        "rust-editor (ubuntu-latest)",
        "rust-editor (windows-latest)",
    }
)


def _sha(value: str) -> str:
    if not re.fullmatch(r"[a-f0-9]{40}", value) or value == "0" * 40:
        raise ValueError("invalid object ID")
    return value


def _positive(value: int) -> int:
    if type(value) is not int or value < 1:
        raise ValueError("invalid run, attempt or PR number")
    return value


def _github(repo: str, token: str) -> Get:
    if not re.fullmatch(r"[\w-]+/[\w.-]+", repo, re.ASCII) or not token:
        raise ValueError("missing GitHub repository or read token")
    if repo.split("/")[1] in {".", ".."}:
        raise ValueError("invalid repository")

    def get(path: str):
        connection = HTTPSConnection("api.github.com", timeout=10)
        try:
            connection.request(
                "GET",
                f"/repos/{repo}/{path}",
                headers={
                    "Authorization": f"Bearer {token}",
                    "Accept": "application/vnd.github+json",
                    "User-Agent": "mudplot-ci-reuse",
                    "X-GitHub-Api-Version": "2022-11-28",
                },
            )
            response = connection.getresponse()
            if response.status != 200:
                raise ValueError("GitHub evidence unavailable")
            limit = 8 * 1024 * 1024
            body = response.read(limit + 1)
            if len(body) > limit:
                raise ValueError("oversize GitHub response")
            return json.loads(body)
        finally:
            connection.close()

    return get


def _page(get: Get, path: str, field: str, limit: int) -> tuple[list[dict], int]:
    page = get(f"{path}?per_page={limit}")
    items, total = page[field], page["total_count"]
    if (
        type(total) is not int
        or total < 0
        or not isinstance(items, list)
        or len(items) != min(limit, total)
    ):
        raise ValueError("incomplete GitHub page")
    return items, total


def _text(value: str) -> str:
    if not isinstance(value, str) or not value:
        raise ValueError("missing workflow source identity")
    return value


def _latest(runs, repo, event, branch, sha):
    for run in runs:  # newest first, order checked by the caller
        if (
            _text(run["event"]) == event
            and _sha(run["head_sha"]) == sha
            and _text(run["head_branch"]) == branch
            and _text(run["repository"]["full_name"]) == repo
            and _text(run["head_repository"]["full_name"]) == repo
            and _text(run["path"]) == ".github/workflows/ci.yml"
        ):
            return run
    return None


def _success(record):
    return record["status"] == "completed" and record["conclusion"] == "success"


def _passed(get, run, *, legacy_main=False):
    if not _success(run):
        return False
    run_id, attempt = _positive(run["id"]), _positive(run["run_attempt"])
    path = f"actions/runs/{run_id}/attempts/{attempt}/jobs"
    jobs, total = _page(get, path, "jobs", PAGE)
    if total > PAGE:
        raise ValueError("incomplete job listing")
    if legacy_main:
        names = {job["name"] for job in jobs}
        if total != len(LEGACY_MAIN_JOBS) or names != LEGACY_MAIN_JOBS:
            raise ValueError("unexpected legacy main jobs")
    else:
        jobs = [j for j in jobs if j["name"] == "Affected checks"]
        if len(jobs) != 1:
            raise ValueError("missing or ambiguous final job")
    for job in jobs:
        if (
            _positive(job["run_id"]) != run_id
            or _positive(job["run_attempt"]) != attempt
            or job["head_sha"] != run["head_sha"]
        ):
            raise ValueError("incorrect job identity")
    return all(_success(job) for job in jobs)


def _commit(get, sha):
    commit = get(f"git/commits/{sha}")
    if commit["sha"] != sha or not isinstance(commit["parents"], list):
        raise ValueError("unexpected Git object")
    return [_sha(p["sha"]) for p in commit["parents"]], _sha(commit["tree"]["sha"])


def _pr_proof(get, runs, repo, before, after):
    # Two entries already make this attribution ambiguous; never follow pages.
    pulls = get(f"commits/{after}/pulls?per_page=2")
    if not isinstance(pulls, list) or len(pulls) > 1:
        raise ValueError("ambiguous commit-to-PR association")
    if not pulls:
        return None
    pr = pulls[0]
    base, head = pr["base"], pr["head"]
    if (
        pr["state"] != "closed"
        or pr["merged_at"] is None
        or pr["merge_commit_sha"] != after
        or base["repo"]["full_name"] != repo
        or base["ref"] != "main"
        or _sha(base["sha"]) != before
        or head["repo"]["full_name"] != repo
    ):
        return None
    if (
        datetime.fromisoformat(pr["merged_at"]).tzinfo is None
        or not isinstance(head["ref"], str)
        or not head["ref"]
    ):
        raise ValueError("incomplete PR identity")
    number, sha = _positive(pr["number"]), _sha(head["sha"])
    run = _latest(runs, repo, "pull_request", head["ref"], sha)
    if run is None:
        return None
    title = rf"Affected CI refs/pull/{number}/merge @ ([a-f0-9]{{40}})"
    match = re.fullmatch(title, run["display_title"])
    if not match:
        return None
    # GitHub sometimes returns [] even for a same-repository pull_request run.
    links = run["pull_requests"]
    if links != []:
        if not isinstance(links, list) or len(links) != 1:
            raise ValueError("ambiguous workflow PR association")
        link = links[0]
        if link["number"] != number or any(
            link[side]["repo"]["id"] != pr[side]["repo"]["id"]
            or link[side]["ref"] != pr[side]["ref"]
            or link[side]["sha"] != pr[side]["sha"]
            for side in ("head", "base")
        ):
            return None
    actual, tree = _commit(get, after)
    pair = [before, sha]
    if actual not in ([before], pair):
        return None
    if _commit(get, _sha(match[1])) != (pair, tree) or not _passed(get, run):
        return None
    return run


def _decide(get: Get, repo: str, before: str, after: str) -> str:
    if _sha(before) == _sha(after):
        return "broad"
    # Use one live workflow listing for both sources. Search-index filters can
    # lag fresh runs. An old base outside the bounded window cannot authorize.
    runs, total = _page(get, WORKFLOW, "workflow_runs", PAGE)
    numbers = [_positive(r["run_number"]) for r in runs]
    if numbers != sorted(set(numbers), reverse=True) or (
        total > PAGE and numbers[0] - numbers[-1] != PAGE - 1
    ):
        raise ValueError("ambiguous workflow run order")
    main = _latest(runs, repo, "push", "main", before)
    if main is None:
        return "broad"
    title = main["display_title"]
    if title == f"CI refs/heads/main @ {before}":
        legacy_main = True
    elif title == f"Affected CI refs/heads/main @ {before}":
        legacy_main = False
    else:
        return "broad"
    if not _passed(get, main, legacy_main=legacy_main):
        return "broad"
    pr = _pr_proof(get, runs, repo, before, after)
    for run in [main, pr] if pr is not None else [main]:
        current = get(f"actions/runs/{run['id']}")
        for key in (
            "id",
            "run_number",
            "run_attempt",
            "status",
            "conclusion",
            "display_title",
            "event",
            "path",
            "head_branch",
            "head_sha",
            "pull_requests",
        ):
            if current[key] != run[key]:
                raise ValueError("workflow run changed during admission")
        for key in ("repository", "head_repository"):
            if current[key]["full_name"] != repo:
                raise ValueError("workflow run repository changed")
    newest, count = _page(get, WORKFLOW, "workflow_runs", 1)
    if count != total or newest[0]["id"] != runs[0]["id"]:
        raise ValueError("workflow listing changed during admission")
    return "reuse" if pr is not None else "changed"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--before")
    parser.add_argument("--after")
    args = parser.parse_args()
    decision = "broad"
    try:
        if (
            os.environ["GITHUB_EVENT_NAME"] == "push"
            and os.environ["GITHUB_REF"] == "refs/heads/main"
            and os.environ["GITHUB_SHA"] == args.after
        ):
            repo = os.environ["GITHUB_REPOSITORY"]
            decision = _decide(
                _github(repo, os.environ["GH_TOKEN"]), repo, args.before, args.after
            )
    except (ValueError, KeyError, TypeError, OSError, HTTPException, RecursionError):
        # Never echo raw response data or credentials in Actions output.
        pass
    print(decision)


if __name__ == "__main__":
    main()
