## ADDED Requirements

### Requirement: Slice 8 close-out re-records the active Darjeeling fixtures
Slice 8 close-out MUST NOT be claimed while `scripts/run_evals.py --destination darjeeling --replay` exits non-zero with `replay_miss` for the active model. The operator MUST run `--destination darjeeling --record` once against that model, then `--replay` twice. Both replay runs MUST exit zero, MUST report the same per-case verdicts and reasons, and MUST NOT call the provider. The other destination suites MUST be run in fixtures-only mode in the same close-out and compared with the existing baseline.

#### Scenario: Replay miss blocks close-out
- **WHEN** Darjeeling `--replay` prints `replay_miss` and exits non-zero
- **THEN** Slice 8 close-out is not claimed and the drill log's legacy-path replay entry is not refreshed as a new pass

#### Scenario: Two replays after record agree
- **WHEN** Darjeeling is recorded once for the active model and then replayed twice
- **THEN** both replays exit zero with identical per-case verdicts and reasons and the provider is not called

### Requirement: A re-record must not hide a pass-rate drop
The re-record MUST be compared with the existing Darjeeling baseline. A drop in non-quarantined pass rate MUST block the close-out task. The operator MUST NOT pass `--update-baseline` to absorb that drop. Baseline files change only under an explicit, separate decision recorded outside this close-out.

#### Scenario: Pass-rate drop blocks the task
- **WHEN** the recorded run's non-quarantined pass rate is lower than the stored baseline
- **THEN** close-out stops and the baseline files stay unchanged

#### Scenario: Update-baseline is not the fix
- **WHEN** an operator would need `--update-baseline` to make the new run match
- **THEN** that flag is not used for this close-out and the task stays open
