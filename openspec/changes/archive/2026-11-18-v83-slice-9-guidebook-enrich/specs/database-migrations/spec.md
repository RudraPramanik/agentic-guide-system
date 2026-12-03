## ADDED Requirements

### Requirement: Places gain a nullable media cache
An Alembic revision MUST add nullable JSONB column `places.media`. It MUST NOT backfill existing rows, MUST NOT drop or retype any existing column, and MUST NOT add a lodging table. Downgrade MUST drop only `places.media`. Upgrade then downgrade then upgrade MUST leave an existing place's other columns intact, with `media` null after the second upgrade.

#### Scenario: Upgrade adds the column on an empty database
- **WHEN** `alembic upgrade head` runs on an empty database
- **THEN** `places` has a nullable `media` column

#### Scenario: Downgrade removes only the new column
- **WHEN** `alembic downgrade -1` runs after that upgrade
- **THEN** `places.media` is gone and the rest of `places` remains

#### Scenario: Existing rows are not rewritten
- **WHEN** upgrade runs against a database that already has places
- **THEN** those rows keep their previous columns and `media` is null
