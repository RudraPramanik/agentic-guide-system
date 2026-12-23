## Context

See proposal.md. `list_stay_stretches` currently returns one primary `stay`. Confirm-as-base currently accepts only `GET /stays` suggestions.

## Goals / Non-Goals

**Goals:**
- Up to three ranked stretch hotels.
- Include the lowest sourced total when prices exist.
- Keep `stay` as the first pick for compatibility.

**Non-Goals:**
- A new confirm endpoint.
- Inventing hotels.

## Decisions

### 1. Additive `stays` list
`StayStretchOut.stay` remains the first ranked hotel. `stays` holds the same ranked picks, up to three.

### 2. Lowest price is forced into the picks
Rank by sourced total present, then distance to the stretch centroid. If the cheapest priced hotel is outside the first three, replace the last pick with that hotel.

### 3. Confirm accepts stretch picks
`set_base_from_stay` looks in current stay suggestions, then current stretch picks.

## Risks / Trade-offs

- [Cheapest hotel is farther] → Include it and keep sourced distance on the card.

## Migration Plan

1. Ship additive OpenAPI fields.
2. Frontend regenerates types and renders `stays`.
