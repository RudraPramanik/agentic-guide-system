## Context

See proposal.md. Stay lookup already uses Nuitée after save. Production hotel rates omit the sandbox mark. Flight plans currently name DAC and IXB and leave fare, flight number, and schedule unknown. The same local key already returned DAC–IXB journeys with a display total, marketing flight numbers, times, airline names, and DEL connections.

## Goals / Non-Goals

**Goals:**
- Live hotel `quote_kind`.
- Post-save flight rates behind a default-off flag.
- Sourced flight facts on the existing flight-plan read.
- Fail-soft unknown copy.

**Non-Goals:**
- Checkout, prebook, or payment.
- Listing every returned journey.
- Raising the 45s generate ceiling.

## Decisions

### 1. Reuse `NUITEE_API_KEY` and add `NUITEE_FLIGHT_V1_ENABLED`
Hotel and flight HTTP stay in `src/geo/nuitee.py`. The key is read only through `get_settings()`. Flight lookup is a separate default-off flag so hotel cards can stay on without flight search.

### 2. Flight lookup stays on `GET /trips/{id}/flight-plan`
After origin and destination airports are known, the read may search one adult in `NUITEE_CURRENCY`. A round trip sends outbound and inbound legs. Generate does not call this read.

### 3. Show the cheapest sourced journey
The adapter picks the journey with the lowest `cheapestOffer.pricing.display.total`. Offer ids stay off the public payload. Outbound and inbound facts come from that journey's segments and connections.

### 4. Additive flight-plan fields
Keep existing status fields. Add optional `fare_total` and `fare_currency` on the plan. Add optional `flight_number`, `airline`, `departure_at`, `arrival_at`, and `connection_airports` on each leg. Status becomes sourced only when the matching fact exists.

### 5. Live hotel quotes
When a stay total is present and the source did not mark sandbox, `quote_kind` is `live`.

## Risks / Trade-offs

- [Cheapest journey connects overnight] → Return sourced connection airports and times.
- [Flight timeout or empty inventory] → Keep the route card and unknown copy.
- [Key leak] → Never log or return the key; never commit `.env`.

## Migration Plan

1. Flags stay default false.
2. Local `.env` may enable the flight flag and keep the key uncommitted.
3. Rollback is flag-off plus unknown fare copy and OSM or unavailable stays.
