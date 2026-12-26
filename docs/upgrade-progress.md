# RiskLens Full Project Upgrade — Progress Tracker

**Baseline Commit:** `ef0c7d9` (branch `main`)
**Tracking Rule:** Every item (M1–M3, R1–R7, Q1, F01–F12) is tracked with status (`pending`, `in_progress`, `completed`, `blocked`), changed files, tests, and verification evidence. Never mark an untested feature as verified.

---

## Phase 0 — Baseline Findings
- **Backend Tests:** Running baseline (`pytest backend/tests -q`).
- **Backend Lint:** `ruff check` passed (`All checks passed!`).
- **ML Pipeline Baseline Observations:**
  - `ml/features.py` mixes post-payment future-derived features (`newbalanceOrig`, `newbalanceDest`, `orig_balance_diff`, `dest_balance_diff`, `error_balance_orig`, `error_balance_dest`, `is_orig_drained`, `is_dest_zero_after`) into `FEATURE_COLUMNS` for all scoring paths.
  - `ml/train.py:time_based_split` slices by row index (`0.70` / `0.85`), dividing time steps across splits (`train_steps: [1, 523]`, `val_steps: [523, 634]`, `test_steps: [634, 744]` in `ml/artifacts/model_registry.json`).
  - `ml/data_generator.py` generates almost one unique `nameOrig` per row, limiting historical customer behavioral profiling.

---

## Phase 1 — Correctness, Privacy & Existing Workflows (R1–R7, Q1)

| ID | Item | Status | Files | Tests & Evidence |
|---|---|---|---|---|
| R1 | Isolate public preview and private data | completed | `backend/app/models/*`, `0003_phase1_isolation_and_snapshots.py`, `deps.py`, `preview.py`, `transactions.py`, `alerts.py`, `batch.py`, `watchlist.py`, `LiveStreamContext.tsx` | `test_r1_workspace_and_public_preview_isolation` PASSED |
| R2 | Fix Alerts and Cases pagination | completed | `AlertsPage.tsx`, `CasesPage.tsx`, `alerts.py` | `test_r2_alerts_pagination_171_records` PASSED (4 pages, 21 on page 4, 0 dupes) |
| R3 | Respect the auto-open setting | completed | `scoring.py`, `alerts.py`, `AlertsPage.tsx` | `test_r3_auto_open_disabled_decouples_alerts_and_manual_open_is_idempotent` PASSED |
| R4 | Align dashboard, reports and chart populations | completed | `dashboard.py`, `reports.py` | `test_r4_dashboard_and_reports_full_population_over_500` PASSED (620 rows) |
| R5 | Make model information trustworthy | completed | `transaction.py`, `scoring.py`, `serializers.py`, `dashboard.py` | Version, scoring_mode & snapshot persisted per decision |
| R6 | Correct the historical impact preview | completed | `scoring.py` (`evaluate_policy_decision`), `settings.py` | `test_r6_historical_impact_replay_and_coverage` PASSED |
| R7 | Align documentation with implementation | completed | `README.md`, `LICENSE`, `docs/upgrade-progress.md` | README aligned with MIT LICENSE, architecture, ML split metrics, and setup/rollback |
| Q1 | Add CSV validation and preview before scoring | completed | `batch.py` (`/batch/validate`), `BatchPage.tsx` | `test_q1_batch_validate_preview_and_escaped_errors` PASSED |

---

## Phase 2 — Repair the ML Pipeline (M1–M3)

| ID | Item | Status | Files | Tests & Evidence |
|---|---|---|---|---|
| M1 | Separate pre-payment scoring from post-payment analysis | completed | `ml/features.py`, `ml/train.py`, `backend/app/services/ml_service.py`, `scoring.py` | `test_m1_pre_payment_features_exclude_future_and_ignore_post_balances` |
| M2 | Fix model selection and time splits | completed | `ml/train.py` | `test_m2_time_split_never_divides_a_step_and_trains_dual_pipelines` (step-grouped, val-only champion selection) |
| M3 | Reproduce the balance experiment | completed | `ml/balance_check.py`, `backend/tests/test_phase2_ml.py` | 32k rows seed=42: RF 48/5/40 TP (FP 4/4/32), XGB 50/6/41 TP (FP 7/3/29) |

---

## Phase 3 — Build the 12 Features (F01–F12)

| ID | Item | Status | Files | Tests & Evidence |
|---|---|---|---|---|
| F02 | Customer Behavior Profiling | completed | `intelligence.py`, `routes/intelligence.py`, `TransactionDrawer.tsx` | `test_f02_f06_f07_transaction_context_and_f03_f09_case_workflows` PASSED |
| F06 | Geographic Risk Detection | completed | `intelligence.py`, `transaction.py`, `TransactionDrawer.tsx` | `test_f02_f06_f07_transaction_context_and_f03_f09_case_workflows` PASSED |
| F07 | Device Intelligence | completed | `intelligence.py`, `transaction.py`, `TransactionDrawer.tsx` | `test_f02_f06_f07_transaction_context_and_f03_f09_case_workflows` PASSED |
| F01 | Fraud Ring Detection and interactive network | completed | `intelligence.py`, `seed.py`, `NetworkModal.tsx`, `CasesPage.tsx` | `test_f01_network_fraud_ring_and_benign_merchant` PASSED + Browser verified |
| F04 | Missed Fraud Explorer | completed | `routes/intelligence.py`, `ModelsPage.tsx` | `test_f04_missed_fraud_and_f05_drift_and_f08_financial_impact` PASSED + Browser verified |
| F08 | Financial Impact Analysis | completed | `routes/intelligence.py`, `SettingsPage.tsx` | `test_f04_missed_fraud_and_f05_drift_and_f08_financial_impact` PASSED (Decimal zero-delta verified) |
| F09 | Human Feedback and Controlled Retraining | completed | `extensions.py`, `routes/intelligence.py`, `CasesPage.tsx`, `ModelsPage.tsx` | `test_f02_f06_f07_transaction_context_and_f03_f09_case_workflows` PASSED |
| F05 | Model Drift and Calibration | completed | `routes/intelligence.py`, `ModelsPage.tsx` | `test_f04_missed_fraud_and_f05_drift_and_f08_financial_impact` PASSED + Browser verified |
| F10 | Shadow Model Testing | completed | `transaction.py`, `routes/intelligence.py`, `ModelsPage.tsx` | `test_f10_shadow_evaluation_does_not_create_alerts_or_cases` PASSED |
| F11 | Sandbox API and Webhooks | completed | `extensions.py`, `routes/sandbox.py`, `SettingsPage.tsx` | `test_f11_sandbox_api_key_idempotency_and_webhook_hmac` PASSED |
| F03 | AI Investigation Assistant | completed | `intelligence.py`, `routes/intelligence.py`, `CasesPage.tsx` | `test_f02_f06_f07_transaction_context_and_f03_f09_case_workflows` PASSED + Browser verified |
| F12 | Interactive Recruiter Tour | completed | `RecruiterTour.tsx`, `AppShell.tsx` | Browser verified (desktop 1440x900 & mobile 390x844) |

---

## Unresolved / Blocked Items
- None. All M1–M3, R1–R7, Q1, and F01–F12 items implemented and verified (`48 passed` pytest, `0` ruff errors, `alembic upgrade head` exit `0`, `tsc` exit `0`, `vite build` exit `0`, browser desktop+mobile verified).
