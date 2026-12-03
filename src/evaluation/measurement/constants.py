"""Named constants for baseline measurement."""

from __future__ import annotations

# Under nearest-rank, p95 equals the sample maximum whenever n < 20. Reporting a
# p95 below that floor would look precise and be wrong. Promote only at n >= 20.
PERCENTILE_MIN_OBSERVATIONS = 20
