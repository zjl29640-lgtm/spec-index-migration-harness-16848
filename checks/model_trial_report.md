# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gpt-6.3-astra` via OpenAI Codex CLI `--json`) inside a physically isolated clean-room workspace containing only the starter source tree and task environment. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gpt-6.3-astra | 18680 / 97 | 5.941 s | edited 0 file(s) |
| 2 | blind_model_attempt_M2 | gpt-6.3-astra | 19523 / 566 | 15.104 s | edited 1 file(s) |
| 3 | blind_model_attempt_M3 | gpt-6.3-astra | 18212 / 2548 | 54.812 s | edited 4 file(s) |
| 4 | blind_model_attempt_M4 | gpt-6.3-astra | 21035 / 815 | 20.278 s | edited 1 file(s) |
| 5 | blind_model_live_grading | gpt-6.3-astra (cumulative clean-room diff) | 0 / 0 | 4.489 s | exit 1 |

## Calibration Summary

- Total API-metered tokens consumed: `77450` input tokens, `4026` output tokens.
- Distinct files modified autonomously by the blind model: `6` (`app/search_migration/documents.py, app/search_migration/indexer.py, app/search_migration/migration.py, app/search_migration/ranking.py, app/search_migration/synonyms.py, app/search_migration/textnorm.py`).
- Complete unified diff preserved in `checks/model_trial_diff.patch` (`16247` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1`).
