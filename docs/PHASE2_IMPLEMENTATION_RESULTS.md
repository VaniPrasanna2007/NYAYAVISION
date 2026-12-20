# NYAYA VISION — Phase-2 Implementation & Verification Results

**Verification Scope:** Phase-2 implementation across **R1**, **R2**, **R3**, **R4**, **R5**, **NYAYA SAHAYAK**, and **NFR** on branch `main`.

---

## 1. R1 — Product Label OCR & Declaration Extraction
- **Dataset Counts (`backend/eval/r1_dataset_manifest.json`):** `16` real retail products, `37` unique SHA-256 genuine product photographs (`0` duplicates, `13` originals `R1-IMG-38..50` still needed to reach `50` genuine photographs), `57` visible development field checks, `0` independently verified second-person annotations (`55` incomplete/pending independent verification).
- **Previous vs. Latest Development Accuracy (`backend/eval/evaluate_r1_accuracy.py --fresh`, cache disabled):**
  - Baseline recorded in [r1_eval_report.json](file:///c:/Users/vanip/Downloads/NYAYAVISION/backend/eval/r1_eval_report.json): **`54/57` (`94.74%`)** (including `43/45` = `95.56%` on baseline 28-photo subset).
  - Latest clean uncached re-run after OCR safety & speed tuning (`b21124a861838e31`): **`54/57` (`94.74%`)**, `0` missed extractions:
    - `MRP`: `7/7` (`100.0%`)
    - `Net Quantity`: `11/11` (`100.0%`)
    - `Consumer Care Phone`: `8/8` (`100.0%`)
    - `Unit Sale Price`: `3/3` (`100.0%`)
    - `Mfg / Pack Date`: `3/3` (`100.0%`)
    - `Manufacturer Name`: `9/10` (`90.0%`)
    - `Product Name`: `13/15` (`86.67%`)
- **Multilingual Script Probes (`hindi_and_telugu_ocr_probes`):** Controlled rendered Hindi Devanagari (`2/2`, mean OCR confidence `95.92%`) and Telugu (`2/2`, `69.26%`) probes pass; real physical Hindi/Telugu packaging photos (`R1-IMG-38..50`) remain externally blocked (`0` physical annotated Hindi/Telugu photos).
- **Automated Gate (`tests/test_r1_gate.py`):** **`35 passed`**.

## 2. R2 — Explainable Legal Metrology Compliance
- **Gazette Verification & Sign-Off Audit ([LEGAL_RULE_VERIFICATION_AUDIT.md](file:///c:/Users/vanip/Downloads/NYAYAVISION/LEGAL_RULE_VERIFICATION_AUDIT.md)):** `14` active provisions (`+1` `NOT_YET_EFFECTIVE` Rule `6(10A)`, `+1` `SUPERSEDED` Rule `5`) pinned to `14` preserved Gazette PDFs. Every active rule strictly remains `PENDING_LEGAL_REVIEW` pending external qualified legal counsel approval.
- **Controlled 20-Case Evaluation (`backend/eval/evaluate_r2_rules.py` -> `backend/eval/r2_controlled_results.json`):**
  - Exact 8-state classification accuracy: **`20/20` (`100.0%`)**, `100.0%` structured explanation completeness, `8` distinct rules tested.
  - Screening flags (`POTENTIAL_ISSUE` / `NOT_DETECTED` / `CONFLICT_DETECTED`): **`8/8` (`100.0%` recall, `100.0%` precision, `0` FP)**.
  - Strict evidence-backed `POTENTIAL_ISSUE` metrics (`issue_metrics`): **`tp=3, fp=0, fn=5, tn=12` -> `37.5%` recall (`0.375`), `100.0%` precision, `0.0%` FPR**.
  - Genuine external 20-label benchmark (`R2.3`): **`0` genuine independently adjudicated known-issue labels** (`acceptance: "BLOCKED"`).

## 3. R3 — Reports, Brand/Category Analytics, Consumer Reporting & Audit Provenance
- **PDF Report Latency (`report_service.py` + `evidence_annotator.py`):**
  - Measured directly on a 3-image inspection (`NYV-20261220-8D2B3E`): **`1.04s`** PDF build (`0.30s` prep + `1.04s` PDF + `0.54s` DOCX = **`1.89s`** total). Also verified **`< 5.0s`** inside the full `pytest --cov=app` E2E test (`test_nfr3_full_inspection_to_report_and_audit_e2e`).
- **Analytics (`analytics_service.py`, `AnalyticsPage.tsx`):** Live MongoDB aggregations returning `brand_distribution` and `category_violation_breakdown` with `category`, `brand`, and `days` filtering and RBAC blocking (`HTTP 403` for `consumer`).
- **Consumer Suspicious-Product Reporting (`consumer_reports.py`, `ConsumerReportsPage.tsx`):** Reference IDs (`CR-YYYYMMDD-XXXXXX`), MIME magic-byte upload validation, owner isolation (`HTTP 403` cross-consumer access), Inspector/Admin triage, and immutable audit entries (`tests/test_r3_consumer_reports_and_analytics.py` passed).
- **Location & Timestamp Logging (`LocationCapture`):** Server UTC timestamps + explicit `granted|denied|unavailable|not_requested` location states persisted without fabricating coordinates.

## 4. R4 — Role-Based Access Control, Validation, Rate Limiting & Security
- **Roles (`consumer`, `viewer`, `inspector`, `reviewer`, `admin`):** Strictly separated (`reviewer` cannot self-promote or be promoted by `scripts/create_admin.py`).
- **HTTP 401 / 403 / 429 & Audit Logs (`tests/test_r4_rate_limit_and_rbac.py`, `rate_limit.py`):** Sliding-window `HTTP 429` + `Retry-After` active across `/auth/login`, `/auth/register`, `/inspections/scan`, `/inspections/live-scan/init`, `/reports/{scan_id}/generate`, `/consumer-reports`, and `/sahayak/conversations/{id}/messages` & `/stream`. Passwords hashed via **Argon2** (`security.py`); `.env` gitignored; `audit_logs` restricted to Admin (`HTTP 403` otherwise).

## 5. R5 — Multilingual UI, TTS, Responsive Mobile & 5-Step Onboarding
- **Browser Suite (`frontend/r5.browser.mjs`):**
  - 5-step role-aware onboarding (`Next` / `Back` / `Skip` / `Finish` / `Replay Guide`) verified in Chrome Playwright.
  - Shared EN / TE / HI language switcher (`html[lang]` synchronized) & brand/category chart translations verified.
  - Client Web Speech (`en-IN`, `te-IN`, `hi-IN`) + backend `/api/v1/sahayak/tts` + visual fallback verified.
  - WCAG DOM checks (accessible names on buttons/inputs/selects/textareas, `img[alt]`, keyboard `Tab`, `0` console/page errors) & zero horizontal overflow across **`360px`**, **`375px`**, **`390px`**, **`768px`**, and **`1280px`** viewports passed.
- **NYAYA SAHAYAK (`eval/evaluate_sahayak_conversations.py`):** **`30/30` (`100.0%`)** across English (`10/10`), Telugu (`10/10`), and Hindi (`10/10`), text-turn average `20.79 ms` (`p95 = 29.47 ms`).

## 6. NFR Verification Summary
- **NFR.1 (< 8s Image Analysis):** **FAIL (CPU Hardware Limit)** — Uncached full 37-image benchmark (`cpu_threads=2`, `Intel64 Family 6 Model 154 Stepping 4`): mean improved **`38.85s` -> `29.36s`** (`cold=26.78s`, `warm_mean=29.43s`, `median=20.30s`, `p95=73.09s`, `max=96.68s`, `2/37 < 8s`).
- **NFR.2 (>= 60% Automated Coverage):** **PASS — `85%`** across `backend/app` (`9897` statements, `1498` missed) via `.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing -v`: **`124 passed, 1 skipped`** (`tests/test_r1_demo.py::test_real_food_pipeline` skipped due to missing optional isolated dataset env), `0` failed. Frontend: `tsc --noEmit`, `vite build`, `npm run test:r1` (`2/2`), `node r5.browser.mjs` all passed.
- **NFR.3 (E2E Integration Flow):** **PASS** — `tests/test_nfr_e2e_flow.py` (`Parle-G` login -> upload -> OCR -> rules -> Reviewer claim/approve -> `<5s` PDF -> audit log) + consumer triage passed.
- **NFR.4 (One-Command Setup):** **PASS (Native Windows)** — `.\start_windows.ps1 -SmokeTest` started MongoDB init, rule seeding, FastAPI `:8000 /api/v1/health`, and Vite `:5173` and shut down cleanly (`exit 0`). `docker-compose.yml` YAML-validated (`mongodb`, `backend`, `frontend`); Docker runtime not installed on host.
