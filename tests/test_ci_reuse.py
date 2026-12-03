"""Exercise the main-push CLI against bounded, GitHub-shaped REST responses."""

import sys
from copy import deepcopy

import pytest
from scripts import ci_reuse as ci

REPO = "example/mudplot"
BEFORE, HEAD, MERGE, AFTER, TREE, OTHER = (c * 40 for c in "abcdef")
BRANCH = "work/impact"
RUNS = "actions/workflows/ci.yml/runs"
PULLS = f"commits/{AFTER}/pulls?per_page=2"


def run(number, sha, branch, event, ref, tested):
    return {
        "id": 1000 + number,
        "run_number": number,
        "run_attempt": 1,
        "head_sha": sha,
        "head_branch": branch,
        "event": event,
        "display_title": f"Affected CI {ref} @ {tested}",
        "path": ".github/workflows/ci.yml",
        "repository": {"full_name": REPO},
        "head_repository": {"full_name": REPO},
        "status": "completed",
        "conclusion": "success",
        "pull_requests": [],
    }


def commit(sha, *parents):
    return {"sha": sha, "parents": [{"sha": p} for p in parents], "tree": {"sha": TREE}}


@pytest.fixture
def evidence():
    main = run(10, BEFORE, "main", "push", "refs/heads/main", BEFORE)
    pr = run(11, HEAD, BRANCH, "pull_request", "refs/pull/20/merge", MERGE)
    current = run(12, AFTER, "main", "push", "refs/heads/main", AFTER)
    current.update(status="in_progress", conclusion=None)
    runs = [current, pr, main]
    api = {
        f"{RUNS}?per_page=100": {"total_count": 3, "workflow_runs": runs},
        f"{RUNS}?per_page=1": {"total_count": 3, "workflow_runs": [current]},
        PULLS: [
            {
                "number": 20,
                "state": "closed",
                "merged_at": "2026-12-02T23:57:27Z",
                "merge_commit_sha": AFTER,
                "head": {"repo": {"full_name": REPO}, "ref": BRANCH, "sha": HEAD},
                "base": {"repo": {"full_name": REPO}, "ref": "main", "sha": BEFORE},
            }
        ],
        f"git/commits/{AFTER}": commit(AFTER, BEFORE),
        f"git/commits/{MERGE}": commit(MERGE, BEFORE, HEAD),
    }
    for r in (main, pr):
        path = f"actions/runs/{r['id']}"
        api[path] = deepcopy(r)
        api[f"{path}/attempts/1/jobs?per_page=100"] = {
            "total_count": 1,
            "jobs": [
                {
                    "name": "Affected checks",
                    "head_sha": r["head_sha"],
                    "run_id": r["id"],
                    "run_attempt": 1,
                    "status": "completed",
                    "conclusion": "success",
                }
            ],
        }
    return api


@pytest.fixture
def decide(monkeypatch, capsys):
    monkeypatch.setenv("GITHUB_EVENT_NAME", "push")
    monkeypatch.setenv("GITHUB_REF", "refs/heads/main")
    monkeypatch.setenv("GITHUB_SHA", AFTER)
    monkeypatch.setenv("GITHUB_REPOSITORY", REPO)
    monkeypatch.setenv("GH_TOKEN", "read-only-test-token")
    monkeypatch.setattr(sys, "argv", ["ci_reuse", "--before", BEFORE, "--after", AFTER])

    def invoke(api):
        def get(path):
            assert path in api, f"unexpected evidence request: {path}"
            return api[path]

        monkeypatch.setattr(ci, "_github", lambda _repo, _token: get)
        ci.main()
        return capsys.readouterr().out

    return invoke


@pytest.mark.parametrize("parents", [(BEFORE,), (BEFORE, HEAD)])
def test_equivalent_squash_or_merge_without_run_pr_links(evidence, decide, parents):
    evidence[f"git/commits/{AFTER}"] = commit(AFTER, *parents)
    assert decide(evidence) == "reuse\n"


def test_nonempty_run_link_must_agree_with_merged_pr(evidence, decide):
    pr = evidence[PULLS][0]
    for side in ("base", "head"):
        pr[side]["repo"]["id"] = 123
    link = deepcopy({key: pr[key] for key in ("number", "base", "head")})
    run = evidence[f"{RUNS}?per_page=100"]["workflow_runs"][1]
    evidence["actions/runs/1011"]["pull_requests"] = run["pull_requests"] = [link]
    assert decide(evidence) == "reuse\n"
    link["base"]["repo"]["id"] = 456
    assert decide(evidence) == "changed\n"


def test_repo_history_beyond_one_page(evidence, decide):
    page = evidence[f"{RUNS}?per_page=100"]
    runs = page["workflow_runs"]
    # The two proofs are inside a complete, ordered window of a long history.
    prefix = [dict(runs[0], run_number=n, id=1000 + n) for n in range(109, 12, -1)]
    page.update(workflow_runs=prefix + runs, total_count=109)
    evidence[f"{RUNS}?per_page=1"] = {"workflow_runs": prefix[:1], "total_count": 109}
    assert decide(evidence) == "reuse\n"
    prefix[0]["run_number"] += 1
    assert decide(evidence) == "broad\n"


@pytest.mark.parametrize(
    ("path", "key", "value"),
    [
        (f"git/commits/{MERGE}", "parents", [{"sha": OTHER}, {"sha": HEAD}]),
        (f"git/commits/{MERGE}", "parents", [{"sha": BEFORE}, {"sha": OTHER}]),
        (f"git/commits/{MERGE}", "parents", [{"sha": HEAD}, {"sha": BEFORE}]),
        (f"git/commits/{MERGE}", "tree", {"sha": OTHER}),
        (f"git/commits/{AFTER}", "parents", [{"sha": OTHER}]),
        (f"git/commits/{AFTER}", "parents", [{"sha": BEFORE}, {"sha": OTHER}]),
    ],
)
def test_stale_or_partial_pr_tree_runs_changed(evidence, decide, path, key, value):
    evidence[path][key] = value
    assert decide(evidence) == "changed\n"


@pytest.mark.parametrize(
    ("side", "key", "value"),
    [
        ("head", "repo", {"full_name": "fork/mudplot"}),
        ("base", "repo", {"full_name": "elsewhere/mudplot"}),
        ("base", "ref", "next"),
        ("base", "sha", OTHER),
        ("head", "ref", "different"),
        ("head", "sha", OTHER),
    ],
)
def test_pr_wrong_source(evidence, decide, side, key, value):
    evidence[PULLS][0][side][key] = value
    assert decide(evidence) == "changed\n"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("display_title", f"Affected CI refs/pull/21/merge @ {MERGE}"),
        ("display_title", f"CI refs/pull/20/merge @ {MERGE}"),
        ("event", "pull_request_target"),
        ("path", ".github/workflows/other.yml"),
        ("head_repository", {"full_name": "fork/mudplot"}),
        ("head_branch", "different"),
        ("head_sha", MERGE),
        ("pull_requests", [{"number": 21}]),
    ],
)
def test_pr_run_does_not_attest_source(evidence, decide, key, value):
    evidence[f"{RUNS}?per_page=100"]["workflow_runs"][1][key] = value
    assert decide(evidence) == "changed\n"


@pytest.mark.parametrize("key,value", [("merged_at", None), ("merge_commit_sha", HEAD)])
def test_pr_not_merged_as_after(evidence, decide, key, value):
    evidence[PULLS][0][key] = value
    assert decide(evidence) == "changed\n"


def test_direct_push_and_ambiguous_pr(evidence, decide):
    pr = evidence[PULLS].pop()
    assert decide(evidence) == "changed\n"
    evidence[PULLS] = [pr, pr]
    assert decide(evidence) == "broad\n"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("status", "in_progress"),
        ("conclusion", "failure"),
        ("display_title", f"Affected CI refs/tags/main @ {BEFORE}"),
        ("display_title", f"CI refs/tags/main @ {BEFORE}"),
        ("event", "pull_request"),
        ("head_sha", AFTER),
    ],
)
def test_previous_main_must_be_proven(evidence, decide, key, value):
    evidence[f"{RUNS}?per_page=100"]["workflow_runs"][2][key] = value
    assert decide(evidence) == "broad\n"


@pytest.fixture
def legacy(evidence):
    run = evidence[f"{RUNS}?per_page=100"]["workflow_runs"][2]
    title = f"CI refs/heads/main @ {BEFORE}"
    evidence["actions/runs/1010"]["display_title"] = run["display_title"] = title
    page = evidence["actions/runs/1010/attempts/1/jobs?per_page=100"]
    job = page["jobs"][0]
    names = (
        "minimum-render",
        "lint-and-test (3.11)",
        "lint-and-test (3.12)",
        "rust-editor (ubuntu-latest)",
        "rust-editor (windows-latest)",
    )
    page.update(jobs=[dict(job, name=name) for name in names], total_count=len(names))
    return evidence


def test_legacy_baseline_only_reuses_new_affected_pr(legacy, decide):
    assert decide(legacy) == "reuse\n"
    pr = legacy[f"{RUNS}?per_page=100"]["workflow_runs"][1]
    pr["display_title"] = f"CI refs/pull/20/merge @ {MERGE}"
    assert decide(legacy) == "changed\n"
    legacy[PULLS] = []
    assert decide(legacy) == "changed\n"


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("conclusion", "skipped"),
        ("status", "in_progress"),
        ("conclusion", "failure"),
        ("name", "lint-and-test (3.12)"),  # duplicate, missing minimum-render
        ("name", "Affected checks"),
        ("head_sha", HEAD),
        ("run_id", 1011),
        ("run_attempt", 2),
    ],
)
def test_legacy_requires_five_exact_successes(legacy, decide, key, value):
    jobs = legacy["actions/runs/1010/attempts/1/jobs?per_page=100"]["jobs"]
    jobs[0][key] = value
    assert decide(legacy) == "broad\n"


def test_legacy_rejects_extra_job_and_partial_rerun(legacy, decide):
    path = "actions/runs/1010"
    page = legacy[f"{path}/attempts/1/jobs?per_page=100"]
    page["jobs"].append(dict(page["jobs"][0], name="other"))
    page["total_count"] += 1
    assert decide(legacy) == "broad\n"

    page["jobs"].pop()
    page["total_count"] -= 1
    run = legacy[f"{RUNS}?per_page=100"]["workflow_runs"][2]
    legacy[path]["run_attempt"] = run["run_attempt"] = 2
    latest = [dict(job, run_attempt=2) for job in page["jobs"]]
    legacy[f"{path}/attempts/2/jobs?per_page=100"] = {"total_count": 5, "jobs": latest}
    assert decide(legacy) == "reuse\n"
    latest.pop()
    legacy[f"{path}/attempts/2/jobs?per_page=100"]["total_count"] = 4
    assert decide(legacy) == "broad\n"


@pytest.mark.parametrize("index,expected", [(1, "changed\n"), (2, "broad\n")])
def test_older_green_run_not_selected(evidence, decide, index, expected):
    page = evidence[f"{RUNS}?per_page=100"]
    failed = {**page["workflow_runs"][index], "id": 1013, "run_number": 13}
    failed["conclusion"] = "failure"
    page["workflow_runs"].insert(0, failed)
    page["total_count"] += 1
    evidence[f"{RUNS}?per_page=1"] = {"total_count": 4, "workflow_runs": [failed]}
    assert decide(evidence) == expected


@pytest.mark.parametrize("field", ["head_sha", "head_branch", "event", "path"])
def test_incomplete_newer_run_cannot_hide_failure(evidence, decide, field):
    page = evidence[f"{RUNS}?per_page=100"]
    failed = {**page["workflow_runs"][1], "id": 1013, "run_number": 13}
    failed.update({field: None, "conclusion": "failure"})
    page["workflow_runs"].insert(0, failed)
    page["total_count"] += 1
    evidence[f"{RUNS}?per_page=1"] = {"total_count": 4, "workflow_runs": [failed]}
    assert decide(evidence) == "broad\n"


@pytest.mark.parametrize("run_id,expected", [(1011, "changed\n"), (1010, "broad\n")])
def test_newer_attempt_does_not_borrow_green_job(evidence, decide, run_id, expected):
    path = f"actions/runs/{run_id}"
    new_jobs = deepcopy(evidence[f"{path}/attempts/1/jobs?per_page=100"])
    new_jobs["jobs"][0].update(run_attempt=2, conclusion="failure")
    evidence[f"{path}/attempts/2/jobs?per_page=100"] = new_jobs
    for r in evidence[f"{RUNS}?per_page=100"]["workflow_runs"]:
        if r["id"] == run_id:
            r["run_attempt"] = 2
    assert decide(evidence) == expected


@pytest.mark.parametrize(
    "key,value",
    [("run_id", 1010), ("head_sha", MERGE), ("run_attempt", 2), ("name", "other")],
)
def test_wrong_or_missing_final_job(evidence, decide, key, value):
    jobs = evidence["actions/runs/1011/attempts/1/jobs?per_page=100"]["jobs"]
    jobs[0][key] = value
    assert decide(evidence) == "broad\n"


def test_new_attempt_or_run_appears_while_reading_proof(evidence, decide):
    evidence["actions/runs/1010"]["run_attempt"] = 2
    assert decide(evidence) == "broad\n"
    evidence["actions/runs/1010"]["run_attempt"] = 1
    evidence[f"{RUNS}?per_page=1"]["total_count"] += 1
    assert decide(evidence) == "broad\n"


@pytest.mark.parametrize("count", [0, 101])
def test_empty_or_truncated_api_response(decide, count):
    page = {"total_count": count, "workflow_runs": []}
    assert decide({f"{RUNS}?per_page=100": page}) == "broad\n"


@pytest.mark.parametrize(
    "key,value",
    [("GITHUB_REF", "refs/tags/main"), ("GITHUB_EVENT_NAME", "pull_request")],
)
def test_not_main_push_never_reads_api(decide, monkeypatch, key, value):
    monkeypatch.setenv(key, value)
    assert decide({}) == "broad\n"


def test_unavailable_api_emits_only_broad(decide, monkeypatch):
    class Unavailable(dict):
        def __contains__(self, _key):
            raise TimeoutError

    assert decide(Unavailable()) == "broad\n"
    monkeypatch.delenv("GH_TOKEN")
    assert decide({}) == "broad\n"
