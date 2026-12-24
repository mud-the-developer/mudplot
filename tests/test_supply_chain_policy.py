"""Source/guard checks are not a substitute for exact artifact verification."""

import json
import subprocess
from datetime import date
from pathlib import Path

import pytest
from scripts import audit_dependencies as audit
from scripts import check_release_source

ROOT = Path(__file__).resolve().parents[1]


def workflow(name):
    return (ROOT / ".github/workflows" / name).read_text(encoding="utf-8")


def test_review_jobs_are_read_only_and_do_not_run_privileged_pr_events():
    for name in ("ci.yml", "qualify.yml", "tex-matrix.yml"):
        text = workflow(name)
        assert "permissions:\n  contents: read" in text
        assert "contents: write" not in text and "id-token: write" not in text
        assert "pull_request_target:" not in text and "workflow_run:" not in text
        assert "continue-on-error:" not in text
        assert "persist-credentials: false" in text


def test_release_writes_are_scoped_and_failed_build_cannot_publish():
    text = workflow("release.yml")
    build, publisher = text.split("\n  github-release:", 1)
    assert 'tags: ["v*"]' in text
    assert "contents: read" in build and "contents: write" not in build
    assert "id-token: write" in build and "attestations: write" in build
    assert "needs: build" in publisher and "contents: write" in publisher
    assert "id-token: write" not in publisher and "attestations: write" not in publisher
    assert "if: always()" not in publisher and "continue-on-error:" not in text
    assert "--clobber" not in publisher and "gh release upload" not in publisher
    assert "--verify-tag" in publisher and "immutable" in publisher


def test_release_artifact_guards_are_explicit():
    text = workflow("release.yml")
    assert "--require-hashes" in (ROOT / "scripts/audit_dependencies.py").read_text(
        encoding="utf-8"
    )
    assert "diff -u" in text and "sha256sum --check --strict SHA256SUMS" in text
    assert (
        "dist/*.whl" in text and "dist/*.tar.gz" in text and "dist/SHA256SUMS" in text
    )
    assert "subject-path:" in text and "gh release view" in text and "exit 1" in text


@pytest.fixture
def release_git(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)

    def git(*args):
        return subprocess.check_output(
            ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", *args],
            text=True,
        ).strip()

    git("init", "--quiet", "--initial-branch=main")
    git("commit", "--allow-empty", "--no-gpg-sign", "--message=release source")
    base = git("rev-parse", "HEAD")
    git("commit", "--allow-empty", "--no-gpg-sign", "--message=main advances")
    git("update-ref", "refs/remotes/origin/main", "HEAD")
    git("checkout", "--quiet", "--detach", base)
    return git


def _ci_api(monkeypatch, sha, *, truncated=None):
    repo = "example/mudplot"
    api = f"repos/{repo}/actions"
    run = {
        "id": 16,
        "run_number": 4,
        "run_attempt": 1,
        "event": "workflow_dispatch",
        "head_branch": "main",
        "head_sha": sha,
        "display_title": f"Qualify refs/heads/main @ {sha}",
        "path": ".github/workflows/qualify.yml",
        "repository": {"full_name": repo},
        "head_repository": {"full_name": repo},
        "status": "completed",
        "conclusion": "success",
    }
    runs = [run]
    jobs = [
        {
            "name": name,
            "head_sha": sha,
            "run_id": 16,
            "run_attempt": 1,
            "status": "completed",
            "conclusion": "success",
        }
        for name in (
            "lint-and-test (3.11)",
            "lint-and-test (3.12)",
            "minimum-render",
            "rust-editor (ubuntu-latest)",
            "rust-editor (windows-latest)",
        )
    ]
    responses = {f"{api}/runs/16": run}
    original = subprocess.check_output

    def pages(field, items, split):
        count = len(items) + (truncated == field)
        parts = items[:split], items[split:]
        return json.dumps([{"total_count": count, field: part} for part in parts])

    def output(cmd, **kwargs):
        if cmd[0] != "gh":
            return original(cmd, **kwargs)
        path = cmd[-1]
        if path == f"{api}/workflows/qualify.yml/runs?per_page=100":
            return pages("workflow_runs", runs, 1)
        if path == f"{api}/runs/16/jobs?filter=all&per_page=100":
            return pages("jobs", jobs, 2)
        return json.dumps(responses[path])

    monkeypatch.setattr(subprocess, "check_output", output)
    return runs, jobs, responses


def test_main_ci_rejects_green_runs_from_other_sources(monkeypatch):
    sha = "a" * 40
    runs, _, _ = _ci_api(monkeypatch, sha)
    (run,) = runs
    runs[:] = [
        run | override
        for override in (
            {"event": "pull_request"},
            {"event": "push"},
            {"head_sha": "b" * 40},
            {"head_branch": "release/candidate"},
            {"display_title": f"Qualify refs/tags/main @ {sha}"},
            {"path": ".github/workflows/ci.yml"},
            {"head_repository": {"full_name": "fork/mudplot"}},
            {"repository": {"full_name": "fork/mudplot"}},
        )
    ]
    with pytest.raises(ValueError, match="full main qualification"):
        check_release_source._check_qualification("example/mudplot", sha)


@pytest.mark.parametrize("field", ["workflow_runs", "jobs"])
def test_main_ci_rejects_truncated_pages(monkeypatch, field):
    sha = "a" * 40
    _ci_api(monkeypatch, sha, truncated=field)
    with pytest.raises(ValueError, match=f"incomplete GitHub {field} listing"):
        check_release_source._check_qualification("example/mudplot", sha)


def test_main_ci_does_not_fall_back_to_an_older_green_run(monkeypatch):
    sha = "a" * 40
    runs, _, _ = _ci_api(monkeypatch, sha)
    runs.append(runs[0] | {"id": 19, "run_number": 5, "conclusion": "failure"})
    with pytest.raises(ValueError, match="full main qualification"):
        check_release_source._check_qualification("example/mudplot", sha)


@pytest.mark.parametrize("conclusion", ["failure", "skipped", "cancelled"])
def test_new_unsuccessful_job_supersedes_old_success(monkeypatch, conclusion):
    sha = "a" * 40
    runs, jobs, _ = _ci_api(monkeypatch, sha)
    runs[0]["run_attempt"] = 2
    jobs.insert(0, jobs[-1] | {"run_attempt": 2, "conclusion": conclusion})
    with pytest.raises(ValueError, match="rust-editor \\(windows-latest\\)"):
        check_release_source._check_qualification("example/mudplot", sha)


def test_main_ci_rejects_a_rerun_started_during_verification(monkeypatch):
    sha = "a" * 40
    runs, _, responses = _ci_api(monkeypatch, sha)
    responses["repos/example/mudplot/actions/runs/16"] = runs[0] | {
        "run_attempt": 2,
        "status": "in_progress",
        "conclusion": None,
    }
    with pytest.raises(ValueError, match="changed during"):
        check_release_source._check_qualification("example/mudplot", sha)


@pytest.mark.parametrize(
    ("case", "error"),
    [
        ("unsigned", None),
        ("verified", None),
        ("partial_rerun", None),
        ("missing_windows", "missing or unsuccessful main CI jobs"),
        ("lightweight", "must be annotated"),
        ("nested", "must directly target the checked-out commit"),
        ("wrong_target", "must directly target the checked-out commit"),
        ("wrong_checkout", "checkout must match"),
        ("non_main", "must be reachable from origin/main"),
        ("remote_moved", "tag object changed"),
        ("replaced_after_build", "tag object changed"),
        ("unverified", "signature is not GitHub-verified"),
    ],
)
def test_release_source_guard_admits_only_the_expected_annotated_tag(
    release_git, monkeypatch, case, error
):
    git = release_git
    name = "v2.0.2"
    ref = f"refs/tags/{name}"
    base = git("rev-parse", "HEAD")
    target = base
    if case == "nested":
        git("tag", "--no-sign", "--annotate", "-m", "inner", "inner")
        target = "refs/tags/inner"
    elif case == "wrong_target":
        target = "refs/remotes/origin/main"
    elif case == "non_main":
        git("commit", "--allow-empty", "--no-gpg-sign", "--message=not on main")
        base = target = git("rev-parse", "HEAD")
    if case == "lightweight":
        git("tag", "--no-sign", name, target)
    else:
        git("tag", "--no-sign", "--annotate", "-m", "release notes", name, target)
    local = git("rev-parse", ref)
    target_type = git("cat-file", "-t", target)
    target_sha = git("rev-parse", target)
    later = git("rev-parse", "refs/remotes/origin/main")
    replacement = None
    if case in ("remote_moved", "replaced_after_build"):
        git("tag", "--no-sign", "--annotate", "-m", "other notes", "replacement", base)
        replacement = git("rev-parse", "refs/tags/replacement")
    api = "repos/example/mudplot/git"
    verification = {
        "verified": case == "verified",
        "reason": {"verified": "valid", "unverified": "bad_signature"}.get(
            case, "unsigned"
        ),
        "signature": "test signature" if case in ("verified", "unverified") else None,
    }
    runs, jobs, responses = _ci_api(monkeypatch, base)
    if case == "partial_rerun":
        runs[0]["run_attempt"] = 2
        retried = jobs[-1] | {"run_attempt": 2}
        jobs[-1]["conclusion"] = "failure"
        jobs.insert(0, retried)
    elif case == "missing_windows":
        jobs.pop()
    responses[f"{api}/ref/tags/{name}"] = {
        "object": {
            "type": git("cat-file", "-t", ref),
            "sha": replacement if case == "remote_moved" else local,
        }
    }
    responses[f"{api}/tags/{local}"] = {
        "object": {"type": target_type, "sha": target_sha},
        "verification": verification,
    }
    args = (
        "example/mudplot",
        ref,
        later if case == "wrong_checkout" else base,
        replacement if case == "replaced_after_build" else None,
    )
    if error:
        with pytest.raises(ValueError, match=error):
            check_release_source.check_source(*args)
    else:
        assert check_release_source.check_source(*args) == local
        assert check_release_source.check_source(*args[:3], local) == local


def test_audit_covers_every_lock_and_off_host_pin_without_resolving(monkeypatch):
    exports = {}
    audited = {}
    digest = "ab" * 32

    def run(argv, *, check, cwd, **kwargs):
        assert check and cwd == ROOT
        if argv[:2] == ["uv", "export"]:
            path = Path(argv[argv.index("--output-file") + 1])
            name = path.name.split(".")[1]
            exports[name] = argv
            pins = [("sample", "1", "sys_platform == 'win32'")]
            if name == "root":
                pins.append(("sample", "2", "sys_platform != 'win32'"))
            path.write_text(
                "".join(
                    f'[[packages]]\nname="{pkg}"\nversion="{ver}"\n'
                    f'marker="{marker}"\nindex="https://pypi.org/simple"\n'
                    f'wheels=[{{hashes={{sha256="{digest}"}}}}]\n'
                    for pkg, ver, marker in pins
                )
            )
        else:
            assert "--require-hashes" in argv and "--disable-pip" in argv
            assert "--strict" in argv and "--ignore-vuln" not in argv
            path = Path(argv[argv.index("--requirement") + 1])
            audited.setdefault(path.name.split(".")[1], []).append(path.read_text())

    monkeypatch.setattr(audit.subprocess, "run", run)
    assert audit.main() == 0
    assert exports.keys() == {"root", "minimum", "audit"}
    assert all("--locked" in argv for argv in exports.values())
    assert "--all-extras" in exports["root"] and "--no-emit-project" in exports["root"]
    for name, script in (
        ("minimum", "check_minimum_versions.py"),
        ("audit", "audit_dependencies.py"),
    ):
        argv = exports[name]
        assert Path(argv[argv.index("--script") + 1]) == ROOT / "scripts" / script
    assert exports["minimum"][exports["minimum"].index("--python") + 1] == "3.11"
    first, second = (f"sample=={v} --hash=sha256:{digest}\n" for v in (1, 2))
    assert audited == {"root": [first, second], "minimum": [first], "audit": [first]}


def _audit_pins(monkeypatch, tmp_path, today, pins, fail_on=None):
    lock = tmp_path / "pylock.root.toml"
    lock.write_text(
        "".join(
            f'[[packages]]\nname="{name}"\nversion="{version}"\n'
            f'index="https://pypi.org/simple"\nsdist={{hashes={{sha256="ab"}}}}\n'
            for name, version in pins
        )
    )
    calls = []

    def run(argv, *, check, cwd):
        assert check and cwd == ROOT
        assert {"--strict", "--require-hashes", "--disable-pip"} <= set(argv)
        lines = Path(argv[argv.index("--requirement") + 1]).read_text().splitlines()
        audited = [line.split()[0] for line in lines]
        ignored = [argv[i + 1] for i, arg in enumerate(argv) if arg == "--ignore-vuln"]
        calls.append((audited, ignored))
        if fail_on in audited:
            raise subprocess.CalledProcessError(1, argv)

    monkeypatch.setattr(audit, "_today", lambda: today)
    monkeypatch.setattr(audit.subprocess, "run", run)
    if fail_on:
        with pytest.raises(subprocess.CalledProcessError):
            audit._audit_lock(lock)
    else:
        audit._audit_lock(lock)
    return calls


def test_audit_exception_covers_only_the_excepted_pin(monkeypatch, tmp_path):
    pins = [
        ("other", "13.0.0"),
        ("pillow", "13.0.0"),
        ("pillow", "13.0.0.post1"),
        ("pillow", "13.0.1"),
        ("pillow", "13.0.0"),
    ]
    day_before = date(2027, 1, 14)
    assert _audit_pins(monkeypatch, tmp_path, day_before, pins) == [
        (["other==13.0.0", "pillow==13.0.0.post1"], []),
        (["pillow==13.0.1"], []),
        (["pillow==13.0.0"], ["CVE-2026-137940"]),
        (["pillow==13.0.0"], ["CVE-2026-137940"]),
    ]


@pytest.mark.parametrize("today", [date(2027, 1, 15), date(2027, 1, 16)])
def test_audit_exception_expires(monkeypatch, tmp_path, today):
    pins = [("other", "1"), ("pillow", "13.0.0")]
    assert _audit_pins(monkeypatch, tmp_path, today, pins) == [
        (["other==1", "pillow==13.0.0"], [])
    ]


def test_other_advisory_on_the_excepted_pin_still_fails(monkeypatch, tmp_path):
    calls = _audit_pins(
        monkeypatch,
        tmp_path,
        date(2027, 1, 14),
        [("pillow", "13.0.0")],
        fail_on="pillow==13.0.0",
    )
    assert calls == [(["pillow==13.0.0"], ["CVE-2026-137940"])]


@pytest.mark.parametrize("fail_at", ["export", "audit"])
def test_minimum_export_or_vulnerability_failure_stops_without_bypass(
    monkeypatch, capsys, fail_at
):
    digest = "ab" * 32

    def run(argv, **kwargs):
        if argv[:2] == ["uv", "export"]:
            path = Path(argv[argv.index("--output-file") + 1])
            assert path.name != "pylock.audit.toml", "continued past a failed lock"
            if fail_at == "export" and path.name == "pylock.minimum.toml":
                raise subprocess.CalledProcessError(7, argv)
            path.write_text(
                '[[packages]]\nname="example"\nversion="1"\nindex="https://pypi.org"\n'
                f'sdist={{hashes={{sha256="{digest}"}}}}\n'
            )
        elif "pylock.minimum.txt" in argv[-1]:
            raise subprocess.CalledProcessError(7, argv)

    monkeypatch.setattr(audit.subprocess, "run", run)
    with pytest.raises(subprocess.CalledProcessError) as error:
        audit.main()
    assert error.value.returncode == 7
    assert "audits OK" not in capsys.readouterr().out
