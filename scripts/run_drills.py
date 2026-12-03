"""Operator drill runner: the resilience suite against a disposable database.

What it does:
- Runs ``tests/resilience`` (marker ``resilience``) in a child pytest process.
- Overlays a few environment variables for that child process only. The overlay is
  never written anywhere.
- Writes one evidence artifact per run to ``evals/drills/`` (drill id, date, git sha,
  operator, environment class, form, assertions with outcomes, overall outcome).

What it refuses:
- ``ENVIRONMENT=production`` in the caller's environment.
- A ``--database-url`` whose database name does not end with a disposable suffix.

What it never does:
- Open, read, or write ``.env``. The runner only records a SHA-256 digest of the
  file before and after the run, so an operator can prove it was byte-identical.
  Note: the child process loads settings the normal way, and pydantic-settings
  reads ``.env`` for keys the overlay does not set. The overlay therefore sets
  every key a drill depends on.
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from urllib.parse import unquote, urlparse

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

DRILL_SUITE = "tests/resilience"
DRILL_MARKER = "resilience"
EVIDENCE_DIR = ROOT / "evals" / "drills"
ENV_FILE = ROOT / ".env"
ENV_FILE_ABSENT = "absent"

PRODUCTION_ENVIRONMENT = "production"
DRILL_ENVIRONMENT = "development"
# A drill database name must end with one of these. ``_test`` matches the suite's own
# derived database; ``_drill`` is for a dedicated drill database.
DISPOSABLE_DB_SUFFIXES: tuple[str, ...] = ("_test", "_drill")
ENVIRONMENT_CLASS = "disposable"
FORM_LIVE = "live"

EXIT_PASS = 0
EXIT_FAIL = 1
EXIT_REFUSED = 2


def env_file_digest(path: Path | None = None) -> str:
    """SHA-256 of the operator env file, or ``absent``. Only the digest is read."""
    target = ENV_FILE if path is None else path
    if not target.exists():
        return ENV_FILE_ABSENT
    return hashlib.sha256(target.read_bytes()).hexdigest()


def refusal_reason(database_url: str | None, environment: str | None) -> str | None:
    """Why a drill must not run, or None when it may run."""
    if environment == PRODUCTION_ENVIRONMENT:
        return "refusing to run drills with ENVIRONMENT=production"
    if not database_url:
        return "--database-url is required and must point at a disposable database"
    db_name = unquote(urlparse(database_url).path.rstrip("/").rsplit("/", 1)[-1])
    if not db_name or not db_name.endswith(DISPOSABLE_DB_SUFFIXES):
        suffixes = ", ".join(DISPOSABLE_DB_SUFFIXES)
        return f"database name {db_name!r} must end with one of: {suffixes}"
    return None


def build_overlay(database_url: str) -> dict[str, str]:
    """Environment for the child process only. Keys here override ``.env``."""
    return {
        "DATABASE_URL": database_url,
        "ENVIRONMENT": DRILL_ENVIRONMENT,
        "REDIS_URL": "",
    }


def git_sha() -> str:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=ROOT,
            capture_output=True,
            text=True,
            check=True,
        )
        return out.stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def parse_junit(path: Path) -> list[dict[str, str]]:
    """Per-test outcomes from a junit XML file: name and passed / failed / skipped."""
    tree = ET.parse(path)
    assertions: list[dict[str, str]] = []
    for case in tree.iter("testcase"):
        name = f"{case.get('classname', '')}::{case.get('name', '')}"
        if case.find("failure") is not None or case.find("error") is not None:
            outcome = "failed"
        elif case.find("skipped") is not None:
            outcome = "skipped"
        else:
            outcome = "passed"
        assertions.append({"name": name, "outcome": outcome})
    return assertions


def overall_outcome(exit_code: int, assertions: Sequence[Mapping[str, str]]) -> str:
    """A drill passes only when pytest exits 0 and no assertion failed or was skipped."""
    if exit_code != 0:
        return "fail"
    if not assertions:
        return "fail"
    if any(a["outcome"] != "passed" for a in assertions):
        return "fail"
    return "pass"


def build_artifact(
    *,
    drill_id: str,
    date: str,
    sha: str,
    operator: str,
    database_name: str,
    assertions: Sequence[Mapping[str, str]],
    exit_code: int,
    env_digest_before: str,
    env_digest_after: str,
) -> dict:
    return {
        "drill_id": drill_id,
        "date": date,
        "git_sha": sha,
        "operator": operator,
        "environment_class": ENVIRONMENT_CLASS,
        "form": FORM_LIVE,
        "database": database_name,
        "suite": DRILL_SUITE,
        "assertions": [dict(a) for a in assertions],
        "exit_code": exit_code,
        "outcome": overall_outcome(exit_code, assertions),
        "env_file_sha256_before": env_digest_before,
        "env_file_sha256_after": env_digest_after,
        "env_file_unchanged": env_digest_before == env_digest_after,
    }


Runner = Callable[[list[str], dict[str, str]], int]


def _run_pytest(args: list[str], env_overlay: dict[str, str]) -> int:
    env = {**os.environ, **env_overlay}
    # check=False on purpose: a failing drill is data. The exit code goes into the artifact.
    completed = subprocess.run(
        [sys.executable, "-m", "pytest", *args], cwd=ROOT, env=env, check=False
    )
    return completed.returncode


def run_drill(
    *,
    database_url: str,
    operator: str,
    out_dir: Path = EVIDENCE_DIR,
    runner: Runner = _run_pytest,
    clock: Callable[[], dt.datetime] = lambda: dt.datetime.now(dt.UTC),
) -> tuple[int, Path | None]:
    """Run the suite once and write the artifact. Returns (exit code, artifact path)."""
    reason = refusal_reason(database_url, os.environ.get("ENVIRONMENT"))
    if reason is not None:
        print(f"drill refused: {reason}", file=sys.stderr)
        return EXIT_REFUSED, None

    now = clock()
    drill_id = f"resilience-{now.strftime('%Y%m%dT%H%M%SZ')}"
    out_dir.mkdir(parents=True, exist_ok=True)
    junit_path = out_dir / f"{drill_id}.junit.xml"

    digest_before = env_file_digest()
    exit_code = runner(
        [DRILL_SUITE, "-m", DRILL_MARKER, f"--junitxml={junit_path}", "-q"],
        build_overlay(database_url),
    )
    digest_after = env_file_digest()

    assertions = parse_junit(junit_path) if junit_path.exists() else []
    artifact = build_artifact(
        drill_id=drill_id,
        date=now.date().isoformat(),
        sha=git_sha(),
        operator=operator,
        database_name=unquote(urlparse(database_url).path.rstrip("/").rsplit("/", 1)[-1]),
        assertions=assertions,
        exit_code=exit_code,
        env_digest_before=digest_before,
        env_digest_after=digest_after,
    )
    artifact_path = out_dir / f"{drill_id}.json"
    artifact_path.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    print(f"{artifact['outcome']}: {artifact_path}")
    return (EXIT_PASS if artifact["outcome"] == "pass" else EXIT_FAIL), artifact_path


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--database-url",
        required=True,
        help="Disposable database URL. The database name must end with a disposable suffix.",
    )
    parser.add_argument("--operator", required=True, help="Operator name recorded in the artifact.")
    args = parser.parse_args(argv)
    code, _path = run_drill(database_url=args.database_url, operator=args.operator)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
