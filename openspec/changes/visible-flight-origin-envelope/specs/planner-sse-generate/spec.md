## MODIFIED Requirements

### Requirement: PlanRequest optional origin
`POST /api/v1/planner/generate` MUST accept optional `origin` on `PlanRequest`. Generate MUST still not call flight, airport HTTP, IP origin, or lodging HTTP. The 45 second generate ceiling MUST stay unchanged.

#### Scenario: Origin travels with the plan request
- **WHEN** a client posts generate with `origin` `DAC`
- **THEN** the planner receives that origin text and the generate stream does not wait on flight HTTP
