"""Read-only baseline measurement over evaluation rows.

Usage:
  python scripts/measure_baseline.py --from-json rows.json --out artifact.json
  python scripts/measure_baseline.py --hours 24 --out artifact.json
  python scripts/measure_baseline.py --derive-tolerance a.json b.json c.json --metric p50_latency_ms
  python scripts/measure_baseline.py --promote --metric p50_latency_ms --left a.json --right b.json \\
      --tolerance 0.05 --cells evals/baselines/measured_cells.json

Never writes evaluation, trip, or run rows. Never invents measured cells.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import select  # noqa: E402

from src.evaluation.measurement.aggregates import (  # noqa: E402
    aggregate_partition,
    exclude_legacy_rows,
    group_by_partition,
)
from src.evaluation.measurement.core import (  # noqa: E402
    derive_tolerance,
    metric_values_from_artifacts,
)
from src.evaluation.measurement.doc_block import (  # noqa: E402
    replace_measured_cells_block,
)
from src.evaluation.measurement.promote import promote_cell  # noqa: E402
from src.evaluation.models import TripEvaluation  # noqa: E402


def _git_sha() -> str:
    try:
        return (
            subprocess.check_output(
                ["git", "rev-parse", "--short", "HEAD"],
                cwd=ROOT,
                stderr=subprocess.DEVNULL,
            )
            .decode()
            .strip()
        )
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def _row_dict(row: TripEvaluation) -> dict[str, Any]:
    return {
        "id": str(row.id),
        "generation_time_ms": int(row.generation_time_ms or 0),
        "llm_model": row.llm_model or "",
        "run_context": row.run_context,
        "used_geo_fallback": bool(row.used_geo_fallback),
        "used_osrm_fallback": bool(row.used_osrm_fallback),
        "token_usage": row.token_usage or {},
        "llm_cost_estimate": (
            float(row.llm_cost_estimate) if row.llm_cost_estimate is not None else None
        ),
        "tool_loop_count": int(row.tool_loop_count or 0),
        "created_at": row.created_at.isoformat() if row.created_at else None,
    }


async def _load_rows_from_db(*, hours: float) -> list[dict[str, Any]]:
    from src.core.database.session import get_session_factory

    # Column is TIMESTAMP WITHOUT TIME ZONE; compare with naive UTC.
    since = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(hours=hours)
    factory = get_session_factory()
    async with factory() as session:
        stmt = (
            select(TripEvaluation)
            .where(TripEvaluation.created_at >= since)
            .order_by(TripEvaluation.created_at.asc())
        )
        rows = list((await session.execute(stmt)).scalars().all())
        # Read-only: no flush / commit of mutations.
        return [_row_dict(row) for row in rows]


def _load_rows_from_json(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        return data["rows"]
    raise SystemExit("JSON must be a list of rows or {\"rows\": [...]}")


def _measure(rows: list[dict[str, Any]], *, window: str) -> dict[str, Any]:
    kept, excluded = exclude_legacy_rows(rows)
    groups = group_by_partition(kept)
    partitions = []
    for key in sorted(groups, key=lambda k: (k[0], k[1], k[2])):
        partitions.append(aggregate_partition(groups[key]))
    return {
        "git_sha": _git_sha(),
        "timestamp": datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        "window": window,
        "row_count": len(rows),
        "excluded_legacy_rows": excluded,
        "partition_count": len(partitions),
        "partitions": partitions,
        "metrics": partitions[0]["metrics"] if len(partitions) == 1 else None,
        "partition": partitions[0]["partition"] if len(partitions) == 1 else None,
    }


def _cmd_measure(args: argparse.Namespace) -> int:
    if args.from_json:
        rows = _load_rows_from_json(Path(args.from_json))
        window = f"from-json:{args.from_json}"
    else:
        rows = asyncio.run(_load_rows_from_db(hours=args.hours))
        window = f"hours={args.hours}"
    artifact = _measure(rows, window=window)
    if args.refuse_mixed and artifact["partition_count"] > 1:
        print("refuse: window spans more than one partition", file=sys.stderr)
        print(json.dumps(artifact, indent=2))
        return 2
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(artifact, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {out}")
    return 0


def _cmd_derive_tolerance(args: argparse.Namespace) -> int:
    paths = [Path(p) for p in args.artifacts]
    if len(paths) < 3:
        print("refuse: derive-tolerance needs at least three artifacts", file=sys.stderr)
        return 2
    arts = [json.loads(p.read_text(encoding="utf-8")) for p in paths]
    values = metric_values_from_artifacts(arts, args.metric)
    if len(values) < 3:
        print(
            f"refuse: metric {args.metric} has fewer than three numeric values",
            file=sys.stderr,
        )
        return 2
    tol = derive_tolerance(values)
    print(
        json.dumps(
            {
                "metric": args.metric,
                "proposed_tolerance": tol,
                "values": values,
                "artifacts": [str(p) for p in paths],
                "wrote": False,
            },
            indent=2,
        )
    )
    return 0


def _cmd_promote(args: argparse.Namespace) -> int:
    left = json.loads(Path(args.left).read_text(encoding="utf-8"))
    right = json.loads(Path(args.right).read_text(encoding="utf-8"))
    left_m = (left.get("metrics") or {}).get(args.metric)
    right_m = (right.get("metrics") or {}).get(args.metric)
    partition = left.get("partition") or {}
    try:
        cell = promote_cell(
            metric=args.metric,
            left=left_m,
            right=right_m,
            tolerance=args.tolerance,
            left_path=str(args.left),
            right_path=str(args.right),
            partition=partition,
            observation_count=int((left.get("metrics") or {}).get("observation_count") or 0),
            measurement_date=datetime.now(timezone.utc).date().isoformat(),
        )
    except ValueError as exc:
        print(f"refuse: {exc}", file=sys.stderr)
        return 2
    cells_path = Path(args.cells)
    if cells_path.is_file():
        doc = json.loads(cells_path.read_text(encoding="utf-8"))
    else:
        doc = {"version": 1, "cells": {}}
    doc.setdefault("cells", {})[args.metric] = cell
    cells_path.parent.mkdir(parents=True, exist_ok=True)
    cells_path.write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    print(f"promoted {args.metric} → {cells_path}")
    if args.sync_doc:
        metrics_doc = Path(args.sync_doc)
        text = metrics_doc.read_text(encoding="utf-8")
        metrics_doc.write_text(replace_measured_cells_block(text, doc), encoding="utf-8")
        print(f"synced {metrics_doc}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--from-json", help="Row list JSON instead of the database")
    parser.add_argument("--hours", type=float, default=24.0)
    parser.add_argument("--out", default=str(ROOT / "evals" / "runs" / "measure-latest.json"))
    parser.add_argument(
        "--refuse-mixed",
        action="store_true",
        help="Exit 2 when the window has more than one partition",
    )
    parser.add_argument(
        "--derive-tolerance",
        nargs="+",
        dest="artifacts",
        metavar="ARTIFACT",
        help="Print proposed tolerance from ≥3 measure artifacts; write nothing",
    )
    parser.add_argument("--metric", default="p50_latency_ms")
    parser.add_argument("--promote", action="store_true")
    parser.add_argument("--left")
    parser.add_argument("--right")
    parser.add_argument("--tolerance", type=float)
    parser.add_argument(
        "--cells",
        default=str(ROOT / "evals" / "baselines" / "measured_cells.json"),
    )
    parser.add_argument(
        "--sync-doc",
        help="Rewrite the marked block in this markdown from measured_cells.json",
    )
    args = parser.parse_args()

    if args.artifacts is not None:
        return _cmd_derive_tolerance(args)
    if args.promote:
        if not args.left or not args.right or args.tolerance is None:
            raise SystemExit("--promote needs --left --right --tolerance")
        return _cmd_promote(args)
    return _cmd_measure(args)


if __name__ == "__main__":
    raise SystemExit(main())
