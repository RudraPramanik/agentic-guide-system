## 1. Origin intake and flight states

- [x] 1.1 Add `match_origin_text` on the local airport table and unit tests for DAC, Dhaka, garbage, and ambiguous London.
- [x] 1.2 Accept optional `origin` on generate, clarify unreadable origin, persist matched origin, keep generate free of IP/geocoder/flight HTTP.
- [x] 1.3 Alembic adds nullable `origin_city` and `origin_iata`. Flight read uses stored origin first, then IP. Dated flag-on missing origin returns `enabled` and `origin_needed`.
- [x] 1.4 Add ownership-scoped `POST /trips/{id}/flight-origin`. Update FE_guide and context.md. Keep generate timeout default 45.
