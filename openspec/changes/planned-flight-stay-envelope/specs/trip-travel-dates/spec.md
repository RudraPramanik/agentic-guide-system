## Purpose

Defines free-text travel date intake on generate, code validation, persistence of a calendar range, and clarification when the range cannot be trusted.

## ADDED Requirements

### Requirement: Generate accepts optional free-text travel dates
`PlanRequest` MUST accept optional `travel_dates: str | None`. Empty or omitted `travel_dates` MUST keep the current day-count generate path. Persistence MUST store only a code-validated `start_date` and `end_date` on the trip. The model MUST NOT invent a date the visitor did not imply.

#### Scenario: Named month range is stored
- **WHEN** generate receives `travel_dates` of `12 January 2027 to 15 January 2027` and the rest of the plan succeeds
- **THEN** the saved trip carries `start_date=2027-01-12` and `end_date=2027-01-15`, and `days` matches the inclusive span

#### Scenario: Empty dates keep the day-count path
- **WHEN** generate receives no `travel_dates` and the brief has no readable dates
- **THEN** generate can still save an itinerary, and the trip has null `start_date` and `end_date`

### Requirement: Unreadable or conflicting dates clarify
When the visitor supplied date text that cannot be validated, or when numeric dates conflict with other dates in the same request, generate MUST end with `clarification_needed` and MUST NOT save a trip with invented dates. Numeric dates MUST prefer day-month when that reading is a real calendar date.

#### Scenario: Garbage date text does not save
- **WHEN** generate receives `travel_dates` that cannot be parsed into a real range
- **THEN** the terminal event is `clarification_needed` and no trip is saved
