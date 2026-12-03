"""Compare flag-off vs flag-on eval reports for Slice 4 exit. Print-only.

Usage:
  python scripts/compare_flag_ab.py --off runs/off.json --on runs/on.json \\
      --tolerances evals/baselines/tolerances.json
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.evaluation.measurement.compare import compare_reports  # noqa: E402


def _tolerances_from_file(path: Path | None) -> dict[str, float]:
    if path is None or not path.is_file():
        return {}
    data = json.loads(path.read_text(encoding="utf-8"))
    out: dict[str, float] = {}
    if not isinstance(data, dict):
        return out
    for name, band in data.items():
        if name.startswith("_") or not isinstance(band, dict):
            continue
        if "tolerance" in band and band["tolerance"] is not None:
            out[str(name)] = float(band["tolerance"])
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--off", required=True, help="Flag-off eval report JSON")
    parser.add_argument("--on", required=True, help="Flag-on eval report JSON")
    parser.add_argument("--tolerances", type=Path, default=None)
    parser.add_argument(
        "--hard-gates-ok",
        action=argparse.BooleanOptionalAction,
        default=True,
    )
    parser.add_argument(
        "--tolerance",
        action="append",
        default=[],
        metavar="NAME=VALUE",
        help="Explicit metric tolerance (overrides file for that name)",
    )
    args = parser.parse_args()

    off = json.loads(Path(args.off).read_text(encoding="utf-8"))
    on = json.loads(Path(args.on).read_text(encoding="utf-8"))
    tolerances = _tolerances_from_file(args.tolerances)
    for item in args.tolerance:
        if "=" not in item:
            raise SystemExit(f"bad --tolerance {item!r}; want NAME=VALUE")
        name, raw = item.split("=", 1)
        tolerances[name] = float(raw)

    result = compare_reports(
        off,
        on,
        tolerances,
        hard_gates_ok=bool(args.hard_gates_ok),
    )
    print(json.dumps(result, indent=2))
    return 0 if result.get("claimed") else 2


if __name__ == "__main__":
    raise SystemExit(main())
