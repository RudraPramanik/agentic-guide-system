## MODIFIED Requirements

### Requirement: Living docs stay in place
The repository MUST keep these files as the living documentation set: `docs/context.md`, `docs/blueprint_final.md`, `docs/v2_blueprint.md`, `docs/steps/wandr_blueprint_version8.md`, `docs/app/system.md`, `docs/app/lld.md`, `docs/app/documentation.md`, `docs/manual/01-orientation.md` through `docs/manual/06-maintenance.md`, `docs/FE_guide.md`, `docs/blueprint_frontend.md`, `docs/steps/blueprint_production.md`, `docs/ci_cd_plan.md`, `docs/next_version.md`, `docs/spec.md`, `docs/issue_solve.md`, `docs/vps.md`, `docs/app/p2guide.md`, and `docs/books/README.md` plus `docs/books/p2-references.md`. Slice/ops archives under `docs/v8.2/` MAY remain as linked references. This change MUST NOT rewrite their technical contracts except for the architecture/manual/lld refresh named in the sibling `developer-manual` delta and the pointer/read-order edits named here. Living docs MUST treat `docs/context.md` as as-built truth and `docs/steps/wandr_blueprint_version8.md` as the v8.3 target plan when they disagree.

#### Scenario: Reader looks for the current backend contract
- **WHEN** a reader or agent needs current architecture, the P0–P7 build contract, the post-P7/v7 build contract, the v8.3 target plan, the FE wire contract, or the production SOP
- **THEN** those documents are still present at the paths above

#### Scenario: Conflict between blueprint and context
- **WHEN** a reader finds a claim in `docs/steps/wandr_blueprint_version8.md` that differs from `docs/context.md`
- **THEN** living architecture and manual docs follow context for what is built, and treat the blueprint as target/plan only

### Requirement: Finished build prompts stay as labeled history
`docs/steps/step0.md`, `docs/steps/step1.md`, `docs/steps/step2.md`, `docs/steps/step3.md`, `docs/steps/step4.md`, `docs/steps/step5.md`, `docs/steps/step5_critic.md`, `docs/steps/step6.md`, and `docs/steps/step7.md` MUST remain. Each MUST open with a banner that the file is historical, that it is not the current build step, and that `docs/context.md` is the checkpoint. `docs/context.md` MUST NOT tell a new session to open `docs/steps/step*.md` as the current step. `docs/steps/wandr_blueprint_version8.md` is NOT a finished step prompt; it remains the living v8.3 target plan and MUST NOT receive a “historical step” banner that would demote it to archive-only.

#### Scenario: New session starts from context
- **WHEN** a reader opens the top of `docs/context.md`
- **THEN** the read order points at `AGENT.md`, `docs/app/system.md`, the two shipped blueprints, and the v8.3 target plan, and does not instruct them to implement the next `docs/steps/step*.md`

#### Scenario: Someone opens an old step prompt
- **WHEN** a reader opens any `docs/steps/step*.md` file listed above as finished prompts
- **THEN** the banner states the file is history and points at `docs/context.md`

#### Scenario: Someone opens the v8.3 blueprint
- **WHEN** a reader opens `docs/steps/wandr_blueprint_version8.md`
- **THEN** it remains a living target plan (not labeled as a finished step0–step7 prompt)
