## ADDED Requirements

### Requirement: Gate reports suite size against §11.2 minima
The eval runner report MUST include the count of non-quarantined cases scored and the count of distinct destinations represented. When non-quarantined cases are fewer than 24 or destinations are fewer than 3, the report MUST include an explicit `SUITE_UNDERSIZED` marker. That marker MUST NOT by itself rewrite baselines. Slice 8 rollout checklists MUST treat `SUITE_UNDERSIZED` as blocking production stage pass even when case-level pass rate is 1.0.

#### Scenario: Undersized suite prints SUITE_UNDERSIZED
- **WHEN** the runner scores 19 non-quarantined cases across one destination
- **THEN** the report includes `SUITE_UNDERSIZED` and the case counts

#### Scenario: Meeting minima omits the undersized marker
- **WHEN** the runner scores at least 24 non-quarantined cases across at least 3 destinations
- **THEN** the report does not include `SUITE_UNDERSIZED`
