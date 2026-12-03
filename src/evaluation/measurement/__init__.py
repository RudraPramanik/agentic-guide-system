"""Pure baseline measurement: aggregates, promotion, gate check, Slice 4 compare.

No database or network I/O. Scripts own reads and writes.
"""

from __future__ import annotations

from src.evaluation.measurement.aggregates import (
    NOT_APPLICABLE,
    UNMEASURED,
    aggregate_partition,
    exclude_legacy_rows,
    group_by_partition,
    partition_key,
)
from src.evaluation.measurement.cap import derive_spend_cap
from src.evaluation.measurement.compare import compare_reports
from src.evaluation.measurement.constants import PERCENTILE_MIN_OBSERVATIONS
from src.evaluation.measurement.core import (
    agree_within_tolerance,
    derive_tolerance,
    nearest_rank_percentile,
    rate,
)
from src.evaluation.measurement.doc_block import (
    DOC_BLOCK_END,
    DOC_BLOCK_START,
    render_measured_cells_block,
)
from src.evaluation.measurement.gate import check_rollout_gate
from src.evaluation.measurement.promote import promote_cell

__all__ = [
    "DOC_BLOCK_END",
    "DOC_BLOCK_START",
    "NOT_APPLICABLE",
    "PERCENTILE_MIN_OBSERVATIONS",
    "UNMEASURED",
    "agree_within_tolerance",
    "aggregate_partition",
    "check_rollout_gate",
    "compare_reports",
    "derive_spend_cap",
    "derive_tolerance",
    "exclude_legacy_rows",
    "group_by_partition",
    "nearest_rank_percentile",
    "partition_key",
    "promote_cell",
    "rate",
    "render_measured_cells_block",
]
