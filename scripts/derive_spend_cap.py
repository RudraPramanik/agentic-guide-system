"""Print a recommended daily spend cap. Never writes settings or .env.

Usage:
  python scripts/derive_spend_cap.py --cost-per-trip 0.50 --daily-volume 100 \\
      --headroom 1.5 --cost-source measured_cells --volume-source product \\
      --headroom-source product
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.measurement.cap import derive_spend_cap  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--cost-per-trip",
        default=None,
        help="Measured cost per trip, or 'unmeasured' / 'unpriced'",
    )
    parser.add_argument("--daily-volume", type=float, required=True)
    parser.add_argument("--headroom", type=float, required=True)
    parser.add_argument("--cost-source", required=True)
    parser.add_argument("--volume-source", required=True)
    parser.add_argument("--headroom-source", required=True)
    args = parser.parse_args()

    raw = args.cost_per_trip
    if raw is None or str(raw).lower() in {"unmeasured", "unpriced", "none", ""}:
        cost: object = raw if raw is not None else None
        if isinstance(cost, str) and cost.lower() in {"none", ""}:
            cost = None
        if isinstance(cost, str) and cost.lower() == "unpriced":
            cost = "unpriced"
        elif isinstance(cost, str) and cost.lower() == "unmeasured":
            cost = "unmeasured"
    else:
        cost = float(raw)

    result = derive_spend_cap(
        cost_per_trip=cost,
        expected_daily_volume=args.daily_volume,
        headroom=args.headroom,
        cost_source=args.cost_source,
        volume_source=args.volume_source,
        headroom_source=args.headroom_source,
    )
    print(json.dumps(result, indent=2))
    print("settings_written: false", file=sys.stderr)
    return 0 if result.get("ok") else 2


if __name__ == "__main__":
    raise SystemExit(main())
