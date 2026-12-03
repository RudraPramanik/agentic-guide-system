"""Dashboard panel check against real persisted evaluation rows.

Usage: python scripts/check_dashboards.py [--limit N]

Read-only. Reads the newest rows from ``trip_evaluations`` and fails (exit 1) when a
panel that is not marked unavailable returns an empty series for rows that should
populate it. Exit 2 when there are no rows to check: an empty database proves
nothing, so it is never reported as a pass.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.core.database.session import (  # noqa: E402
    dispose_engine,
    get_session_factory,
)
from src.evaluation.panels import (  # noqa: E402
    check_panels,
    evaluate_panels,
    row_from_evaluation,
)
from src.evaluation.repository import EvaluationRepository  # noqa: E402

EXIT_OK = 0
EXIT_PANEL_FAILED = 1
EXIT_NO_ROWS = 2

DEFAULT_LIMIT = 50


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Check dashboard panels on real rows.")
    parser.add_argument(
        "--limit",
        type=int,
        default=DEFAULT_LIMIT,
        help=f"Newest rows to read (default: {DEFAULT_LIMIT})",
    )
    return parser.parse_args()


async def run(limit: int) -> int:
    factory = get_session_factory()
    async with factory() as session:
        evaluations = await EvaluationRepository(session).list_recent(limit)
    rows = [row_from_evaluation(e) for e in evaluations]
    if not rows:
        print("no evaluation rows: nothing to check", file=sys.stderr)
        return EXIT_NO_ROWS

    results = evaluate_panels(rows)
    report = {
        key: {
            "available": r.available,
            "applicable_rows": r.applicable_rows,
            "excluded_rows": r.excluded_rows,
            "not_applicable": r.not_applicable,
            "summary": r.summary,
        }
        for key, r in results.items()
    }
    print(json.dumps({"rows": len(rows), "panels": report}, indent=2, default=str))

    failures = check_panels(rows)
    for failure in failures:
        print(f"FAIL {failure}", file=sys.stderr)
    return EXIT_PANEL_FAILED if failures else EXIT_OK


async def main() -> int:
    args = _parse_args()
    try:
        return await run(args.limit)
    finally:
        await dispose_engine()


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
