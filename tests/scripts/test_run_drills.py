"""Operator drill runner: refusal paths, overlay, outcome rules, artifact schema, env digest.

No database and no subprocess: the runner takes an injectable pytest runner.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import pytest

from scripts import run_drills
from scripts.run_drills import (
    ENV_FILE_ABSENT,
    EXIT_FAIL,
    EXIT_PASS,
    EXIT_REFUSED,
    build_artifact,
    build_overlay,
    env_file_digest,
    overall_outcome,
    parse_junit,
    refusal_reason,
    run_drill,
)

GOOD_URL = "postgresql+asyncpg://wandr:secret@localhost:5433/wandr_drill"
TEST_URL = "postgresql+asyncpg://wandr:secret@localhost:5433/wandr_test"
FIXED_NOW = dt.datetime(2026, 11, 26, 12, 0, 0, tzinfo=dt.UTC)

PASSING_JUNIT = """<?xml version="1.0" encoding="utf-8"?>
<testsuites>
  <testsuite name="pytest" tests="2" failures="0" errors="0" skipped="0">
    <testcase classname="tests.resilience.test_a" name="test_one" time="0.1"/>
    <testcase classname="tests.resilience.test_a" name="test_two" time="0.2"/>
  </testsuite>
</testsuites>
"""


# ── Refusal paths ───────────────────────────────────────────────────────────


def test_refuses_production_from_the_callers_environment() -> None:
    assert refusal_reason(GOOD_URL, "production") is not None


def test_allows_a_non_production_caller_environment() -> None:
    assert refusal_reason(GOOD_URL, "development") is None
    assert refusal_reason(GOOD_URL, None) is None


@pytest.mark.parametrize("url", [None, ""])
def test_refuses_a_missing_database_url(url: str | None) -> None:
    assert refusal_reason(url, None) is not None


@pytest.mark.parametrize(
    "url",
    [
        "postgresql+asyncpg://wandr:secret@localhost:5433/wandr",
        "postgresql+asyncpg://wandr:secret@localhost:5433/wandr_prod",
        "postgresql+asyncpg://wandr:secret@localhost:5433/drill_wandr_live",
    ],
)
def test_refuses_a_database_without_a_disposable_suffix(url: str) -> None:
    reason = refusal_reason(url, None)
    assert reason is not None
    assert "must end with one of" in reason


@pytest.mark.parametrize("url", [GOOD_URL, TEST_URL])
def test_accepts_each_disposable_suffix(url: str) -> None:
    assert refusal_reason(url, None) is None


def test_suffix_check_reads_the_database_name_not_the_host() -> None:
    url = "postgresql+asyncpg://wandr:secret@wandr_drill.example.com:5433/wandr"
    assert refusal_reason(url, None) is not None


def test_run_drill_refuses_production_without_running_or_writing(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("ENVIRONMENT", "production")
    calls: list = []

    def runner(args, overlay):
        calls.append(args)
        return 0

    code, path = run_drill(
        database_url=GOOD_URL,
        operator="op",
        out_dir=tmp_path,
        runner=runner,
        clock=lambda: FIXED_NOW,
    )

    assert code == EXIT_REFUSED
    assert path is None
    assert calls == []
    assert list(tmp_path.iterdir()) == []


def test_run_drill_refuses_a_non_disposable_database(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    code, path = run_drill(
        database_url="postgresql+asyncpg://wandr:secret@localhost:5433/wandr",
        operator="op",
        out_dir=tmp_path,
        runner=lambda args, overlay: pytest.fail("runner must not be called"),
        clock=lambda: FIXED_NOW,
    )
    assert code == EXIT_REFUSED
    assert path is None


# ── Overlay ─────────────────────────────────────────────────────────────────


def test_overlay_sets_the_database_and_clears_redis_for_the_child_only() -> None:
    overlay = build_overlay(GOOD_URL)
    assert overlay["DATABASE_URL"] == GOOD_URL
    assert overlay["REDIS_URL"] == ""
    assert overlay["ENVIRONMENT"] != "production"


def test_overlay_never_names_the_env_file() -> None:
    assert ".env" not in " ".join(build_overlay(GOOD_URL).keys())


# ── Outcome rules ───────────────────────────────────────────────────────────


def test_pass_requires_exit_zero_and_every_assertion_passed() -> None:
    assert overall_outcome(0, [{"name": "a", "outcome": "passed"}]) == "pass"


@pytest.mark.parametrize(
    ("exit_code", "assertions"),
    [
        (1, [{"name": "a", "outcome": "passed"}]),
        (0, [{"name": "a", "outcome": "failed"}]),
        (0, [{"name": "a", "outcome": "skipped"}]),
        (0, []),
    ],
    ids=["nonzero_exit", "failed_assertion", "skipped_assertion", "no_assertions"],
)
def test_anything_else_is_a_fail(exit_code: int, assertions: list[dict]) -> None:
    assert overall_outcome(exit_code, assertions) == "fail"


def test_parse_junit_reports_pass_fail_and_skip(tmp_path) -> None:
    path = tmp_path / "j.xml"
    path.write_text(
        """<testsuites><testsuite>
        <testcase classname="c" name="ok"/>
        <testcase classname="c" name="bad"><failure message="x"/></testcase>
        <testcase classname="c" name="err"><error message="y"/></testcase>
        <testcase classname="c" name="skip"><skipped/></testcase>
        </testsuite></testsuites>""",
        encoding="utf-8",
    )
    outcomes = {a["name"]: a["outcome"] for a in parse_junit(path)}
    assert outcomes == {
        "c::ok": "passed",
        "c::bad": "failed",
        "c::err": "failed",
        "c::skip": "skipped",
    }


# ── Artifact schema ─────────────────────────────────────────────────────────

REQUIRED_KEYS = {
    "drill_id",
    "date",
    "git_sha",
    "operator",
    "environment_class",
    "form",
    "database",
    "suite",
    "assertions",
    "exit_code",
    "outcome",
    "env_file_sha256_before",
    "env_file_sha256_after",
    "env_file_unchanged",
}


def test_artifact_has_every_required_field_and_no_credentials() -> None:
    artifact = build_artifact(
        drill_id="resilience-20261126T120000Z",
        date="2026-11-26",
        sha="abc123",
        operator="ops",
        database_name="wandr_drill",
        assertions=[{"name": "t", "outcome": "passed"}],
        exit_code=0,
        env_digest_before="x" * 64,
        env_digest_after="x" * 64,
    )
    assert REQUIRED_KEYS <= artifact.keys()
    assert artifact["form"] == "live"
    assert artifact["environment_class"] == "disposable"
    assert artifact["outcome"] == "pass"
    assert artifact["env_file_unchanged"] is True
    assert "secret" not in json.dumps(artifact)


def test_artifact_marks_a_changed_env_file() -> None:
    artifact = build_artifact(
        drill_id="d",
        date="2026-11-26",
        sha="abc",
        operator="ops",
        database_name="wandr_drill",
        assertions=[{"name": "t", "outcome": "passed"}],
        exit_code=0,
        env_digest_before="a" * 64,
        env_digest_after="b" * 64,
    )
    assert artifact["env_file_unchanged"] is False


# ── End to end with an injected runner ──────────────────────────────────────


def _writes_junit(xml: str, exit_code: int):
    def runner(args, overlay):
        junit = next(a for a in args if a.startswith("--junitxml="))
        Path(junit.split("=", 1)[1]).write_text(xml, encoding="utf-8")
        assert overlay["DATABASE_URL"] == GOOD_URL
        assert "resilience" in args and "tests/resilience" in args
        return exit_code

    return runner


def test_run_drill_writes_a_passing_artifact(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    code, path = run_drill(
        database_url=GOOD_URL,
        operator="ops",
        out_dir=tmp_path,
        runner=_writes_junit(PASSING_JUNIT, 0),
        clock=lambda: FIXED_NOW,
    )
    assert code == EXIT_PASS
    assert path is not None and path.parent == tmp_path
    artifact = json.loads(path.read_text(encoding="utf-8"))
    assert artifact["outcome"] == "pass"
    assert artifact["database"] == "wandr_drill"
    assert {a["name"] for a in artifact["assertions"]} == {
        "tests.resilience.test_a::test_one",
        "tests.resilience.test_a::test_two",
    }


def test_run_drill_fails_when_the_child_fails(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    failing = PASSING_JUNIT.replace(
        '<testcase classname="tests.resilience.test_a" name="test_two" time="0.2"/>',
        '<testcase classname="tests.resilience.test_a" name="test_two" time="0.2">'
        '<failure message="boom"/></testcase>',
    )
    code, path = run_drill(
        database_url=GOOD_URL,
        operator="ops",
        out_dir=tmp_path,
        runner=_writes_junit(failing, 1),
        clock=lambda: FIXED_NOW,
    )
    assert code == EXIT_FAIL
    assert json.loads(path.read_text(encoding="utf-8"))["outcome"] == "fail"


def test_run_drill_fails_when_no_junit_is_written(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    code, path = run_drill(
        database_url=GOOD_URL,
        operator="ops",
        out_dir=tmp_path,
        runner=lambda args, overlay: 0,
        clock=lambda: FIXED_NOW,
    )
    assert code == EXIT_FAIL
    assert json.loads(path.read_text(encoding="utf-8"))["outcome"] == "fail"


# ── The operator env file is never modified ─────────────────────────────────


def test_env_file_digest_is_absent_when_missing(tmp_path) -> None:
    assert env_file_digest(tmp_path / ".env") == ENV_FILE_ABSENT


def test_run_drill_leaves_the_env_file_byte_identical(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    env_file = tmp_path / ".env"
    original = b"DATABASE_URL=postgresql+asyncpg://u:p@h:5433/wandr\nREDIS_URL=https://x\n"
    env_file.write_bytes(original)
    monkeypatch.setattr(run_drills, "ENV_FILE", env_file)

    _code, path = run_drill(
        database_url=GOOD_URL,
        operator="ops",
        out_dir=tmp_path / "out",
        runner=_writes_junit(PASSING_JUNIT, 0),
        clock=lambda: FIXED_NOW,
    )

    assert env_file.read_bytes() == original
    artifact = json.loads(path.read_text(encoding="utf-8"))
    assert artifact["env_file_unchanged"] is True
    assert artifact["env_file_sha256_before"] == artifact["env_file_sha256_after"]


def test_run_drill_reports_an_env_file_that_was_changed(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ENVIRONMENT", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_bytes(b"A=1\n")
    monkeypatch.setattr(run_drills, "ENV_FILE", env_file)

    def tampering_runner(args, overlay):
        env_file.write_bytes(b"A=2\n")
        return _writes_junit(PASSING_JUNIT, 0)(args, overlay)

    _code, path = run_drill(
        database_url=GOOD_URL,
        operator="ops",
        out_dir=tmp_path / "out",
        runner=tampering_runner,
        clock=lambda: FIXED_NOW,
    )
    artifact = json.loads(path.read_text(encoding="utf-8"))
    assert artifact["env_file_unchanged"] is False
