"""Production posture check. Pure: reads settings, returns named faults, does no I/O.

Rate limiting and the planner cache are process-local when ``REDIS_URL`` is empty.
That is valid for one worker, so by default the fault is logged and startup
continues. ``PRODUCTION_REQUIRE_SHARED_STATE`` makes it fatal for multi-worker
operators. The number of workers cannot be detected from inside one process, so
the check does not try.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

# Value of ``ENVIRONMENT`` that means production. Matches the literal used by auth
# cookie policy, so the two cannot disagree about what production is.
PRODUCTION_ENVIRONMENT = "production"

FAULT_PROCESS_LOCAL_STATE = "process_local_shared_state"


@dataclass(frozen=True)
class PostureFault:
    code: str
    detail: str
    fatal: bool


def evaluate_posture(settings: Any) -> list[PostureFault]:
    """Named faults for the current settings. Empty list means no fault."""
    faults: list[PostureFault] = []
    if settings.ENVIRONMENT == PRODUCTION_ENVIRONMENT and not settings.REDIS_URL:
        faults.append(
            PostureFault(
                code=FAULT_PROCESS_LOCAL_STATE,
                detail=(
                    "rate limiting and the planner cache are process-local "
                    "(REDIS_URL is empty); they are not shared across workers"
                ),
                fatal=settings.PRODUCTION_REQUIRE_SHARED_STATE is True,
            )
        )
    return faults


def enforce_posture(settings: Any, log: Any) -> None:
    """Log every fault. Raise only for a fatal one, so a strict posture stops startup."""
    faults = evaluate_posture(settings)
    for fault in faults:
        log.error(
            "posture_fault",
            code=fault.code,
            detail=fault.detail,
            fatal=fault.fatal,
        )
    fatal = [fault for fault in faults if fault.fatal]
    if fatal:
        reasons = "; ".join(f"{fault.code}: {fault.detail}" for fault in fatal)
        raise RuntimeError(
            "Wandr API cannot start: production posture check failed "
            f"({reasons}). Set REDIS_URL, or unset PRODUCTION_REQUIRE_SHARED_STATE "
            "to run a single worker with process-local state."
        )
