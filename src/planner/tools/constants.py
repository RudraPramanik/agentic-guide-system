"""Named constants for planner tools — no magic numbers in tool bodies."""

RANK_EXPLANATION_TOP_N = 5
SEARCH_EXPAND_FACTOR = 1.5
SEARCH_DEFAULT_TOP_K = 20
# Eval record/replay retrieves the indexed destination set so Qdrant top-20
# cutoff drift across machines does not change the replay prompt hash.
EVAL_SEARCH_TOP_K = 100
SEARCH_DEFAULT_RADIUS_KM = 30.0
