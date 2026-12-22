## 1. Settings and OpenAPI

- [x] 1.1 Add `NUITEE_STAY_V1_ENABLED=false`, empty `NUITEE_API_KEY`, and Nuitée URL/timeout/currency defaults on `Settings` and `.env.example`. Read them only through `get_settings()`. Leave `PLANNER_GENERATION_TIMEOUT_SECONDS` at 45. Do not commit `.env`.
- [x] 1.2 Extend `LodgingSuggestionOut` with optional sourced card fields and sandbox `quote_kind`. Keep `place_id` as the confirm identity.

## 2. Post-save lookup

- [x] 2.1 Add `src/geo/nuitee.py` hotel list and dated rates lookup. Default one room and two adults. Fail soft to `[]`.
- [x] 2.2 After save, stay reads use Nuitée when the flag and key allow it, persist lodging rows, and fall back to OSM then empty. Generate MUST NOT call Nuitée.
- [x] 2.3 Return sourced photo, rating, and stay total only when present. Label sandbox quotes. Keep nearby stretches on one primary hotel and stays off GeoJSON.

## 3. Docs and tests

- [x] 3.1 Update `docs/FE_guide.md` and `docs/context.md`. Add lodging and stretch tests for flag-off, sourced cards, OSM fallback, and generate isolation.
