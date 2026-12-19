# NYAYA VISION — R1 & R2 Final Acceptance Report

**Repository:** `https://github.com/VaniPrasanna2007/NYAYAVISION` (`main`)  
**Scope:** R1 (Genuine Packaged Product Label Extraction & OCR) and R2 (Explainable Legal Metrology Compliance Rules & Verification Audit)  
**Verified Commits on `origin/main`:** `514f099` (R2 legal audit & 14-rule sign-off worksheet), `5383b64` (OCR & declaration extraction improvements + regression tests), `0fe0453` (updated `r1_eval_report.json`)

---

## Executive Acceptance Summary

| Requirement / Acceptance Gate | Result | Evidence / Measured Metrics |
| :--- | :--- | :--- |
| **R1-A:** 50 genuine annotated product photos benchmark | **BLOCKED** | `37` unique SHA-256 genuine photos verified across `16` products locally (`13` missing; `BLOCKED BY MISSING DATA`). No synthetic images used as genuine photos. |
| **R1-B:** >= 85% field-level extraction accuracy on available genuine labels | **PASS** | **`86.11%`** overall (`31/36` annotated checks: `31` correct, `4` incorrect, `1` missed; `baseline_28` tier: **`92.0%`** [`23/25`]). |
| **R1-C:** Regional Hindi & Telugu OCR support | **PASS** | Controlled rendered-script probes: Hindi **`2/2`** (`62.55%` mean conf, `devanagari`), Telugu **`2/2`** (`46.41%` mean conf, `mixed`). Real physical Hindi/Telugu product packages: **NOT VERIFIED** (unavailable locally). |
| **R2-A:** Active legal rules & source grounding (>= 12 statutory checks) | **PASS** | `16` entries in `backend/app/knowledge_base/mvp_rules_subset.json` (`14` active rules, `1` deferred `NOT_YET_EFFECTIVE` `LM-PCR-R6-10A`, `1` historical `SUPERSEDED` `LM-PCR-R5-OMITTED`) backed by `14` Gazette PDFs (`sources_manifest.json`). |
| **R2-B:** >= 90% known-violation detection on 20 labeled cases | **PASS** | **`100.0%`** exact classification (`20/20`), **`100.0%`** recall (`tp=8, fn=0`), **`100.0%`** precision (`fp=0`, `FPR=0.0`), **`100.0%`** explanation completeness. |
| **R2-C:** Uncertainty & manual-review classification handling | **PASS** | `7/7` uncertainty cases matched exactly (`R2-07`, `R2-12`, `R2-13`, `R2-17` -> `MANUAL_CHECK`; `R2-18` -> `EVIDENCE_INSUFFICIENT`; `R2-19` -> `UNREADABLE`; `R2-16` -> `CONFLICT_DETECTED`). |
| **R2-D:** Qualified external legal practitioner sign-off | **BLOCKED** | All `14` active rules intentionally remain `PENDING_LEGAL_REVIEW` (`all_rules_pending_legal_review: true`). 14-row sign-off worksheet prepared in `LEGAL_RULE_VERIFICATION_AUDIT.md`. |
| **Engineering:** Backend test suite, frontend build & live health | **PASS** | `pytest -q`: **`64 passed`** (`0 failed`, `511.17s`); `tests/test_production_quality_upgrade.py`: **`7 passed`**; `/api/v1/health`: HTTP `200`; `npm run typecheck && npm run build`: built cleanly (`22.04s`, zero frontend changes afterward). |

---

## Part 1 — R1: Label Extraction from Genuine Product Photos

**Source Report:** [`backend/eval/r1_eval_report.json`](../backend/eval/r1_eval_report.json)  
**Evaluation Script:** [`backend/eval/evaluate_r1_accuracy.py`](../backend/eval/evaluate_r1_accuracy.py)  
**Pipeline Cache Version:** `b7d44e8ce3afc514`

### 1.1 Genuine Dataset Coverage (`BLOCKED` on 50-photo count)

- **Target:** `50` unique genuine annotated packaged-product photos
- **Available Locally:** `37` unique SHA-256 genuine images across `16` products (`36` annotated field checks)
- **Missing:** `13` genuine photos (storage audit confirmed `0` unmanifested unique raw product hashes in `backend/storage/inspections/*/raw/`)
- **Status:** **BLOCKED** — genuine photos must be captured externally; no synthetic images were added or substituted.

### 1.2 Per-Field Extraction Accuracy (`PASS` — `86.11%`)

| Declaration Field | Evaluated | Matched | Incorrect | Missed | Accuracy |
| :--- | :---: | :---: | :---: | :---: | :---: |
| `manufacturer_name` | 7 | 7 | 0 | 0 | **100.00%** |
| `net_quantity` | 6 | 6 | 0 | 0 | **100.00%** |
| `mrp` | 4 | 4 | 0 | 0 | **100.00%** |
| `unit_sale_price` | 1 | 1 | 0 | 0 | **100.00%** |
| `mfg_pack_date` | 1 | 1 | 0 | 0 | **100.00%** |
| `product_name` | 14 | 11 | 3 | 0 | **78.57%** |
| `consumer_care_phone` | 3 | 1 | 1 | 1 | **33.33%** |
| **Total / Overall** | **36** | **31** | **4** | **1** | **86.11%** |

- **`baseline_28` Tier Accuracy:** `23/25` (**`92.0%`**)
- **Retake Flagged Images:** `2`
- **Multi-Script OCR Capabilities (`detect_ocr_engine_capabilities`):**
  - Primary Latin/English: RapidOCR PP-OCRv4 ONNX (`latin`, `digits`)
  - Hindi / Telugu / Unenhanced Statutory Panel Fallback: EasyOCR (`hi+en`, `te+en`, `en`)
  - Hindi controlled probe: `2/2` (`mrp`, `net_quantity`), dominant script `devanagari`, mean confidence `62.55%`, duration `29556.6 ms`
  - Telugu controlled probe: `2/2` (`mrp`, `net_quantity`), dominant script `mixed` (`latin`, `telugu`), mean confidence `46.41%`, duration `10794.9 ms`

### 1.3 Observed Remaining Failure Cases (`5` of `36` checks)

| Product ID | Field | Expected | Predicted | Outcome |
| :--- | :--- | :--- | :--- | :--- |
| `R1-PROD-02-HALDIRAM` | `product_name` | `ALOO BHUJIA` | `ALOBHUIA SEY HALDIRAM'S` | `incorrect` |
| `R1-PROD-04-BISLERI` | `consumer_care_phone` | `1800-121-1007` | `null` | `missed` |
| `R1-PROD-13-LAYS-HOTCHIPS` | `product_name` | `LAYS ASIAN FIERY CHILLI` | `LAYS ASIANFERY CHILL` | `incorrect` |
| `R1-PROD-13-LAYS-HOTCHIPS` | `consumer_care_phone` | `1800224020` | `1800224024` | `incorrect` |
| `R1-PROD-16-LAYS-HOTCHIPS-FRONT` | `product_name` | `LAYS ASIAN FIERY CHILLI` | `LAYS HOT CHPSY` | `incorrect` |

### 1.4 OCR Processing Timings (Measured Benchmark Run)

- **Cache metrics during benchmark:** `6` hits, `72` misses
- **Average per product (`16` products):** `preprocess_ms: 3347.5 ms`, `ocr_ms: 53225.1 ms`, `rule_engine_ms: 3.9 ms`, `total_ms: 56576.5 ms` (~`56.6 s/product`)
- **Average per image (`37` images):** `preprocess_ms: 1447.6 ms`, `ocr_ms: 23016.3 ms`, `total_ms: 24463.8 ms` (~`24.5 s/image`)

---

## Part 2 — R2: Explainable Legal Metrology Compliance Rules

**Source Report:** [`backend/eval/r2_eval_report.json`](../backend/eval/r2_eval_report.json)  
**Evaluation Script:** [`backend/eval/evaluate_r2_rules.py`](../backend/eval/evaluate_r2_rules.py)  
**Legal Audit & Sign-Off Worksheet:** [`LEGAL_RULE_VERIFICATION_AUDIT.md`](../LEGAL_RULE_VERIFICATION_AUDIT.md)

### 2.1 Rule Catalog & Gazette Source Verification (`PASS` on structure; `BLOCKED` on external sign-off)

- **Source Manifest (`sources_manifest.json`):** `14` primary Legal Metrology / Gazette PDF documents tracked with page & provision references.
- **Rules Subset (`mvp_rules_subset.json`):** `16` structured rule definitions (`14` active rules with status `PENDING_LEGAL_REVIEW`, `1` deferred rule `LM-PCR-R6-10A` with `NOT_YET_EFFECTIVE`, `1` superseded entry `LM-PCR-R5-OMITTED` with `SUPERSEDED`).
- **Sign-Off Status:** **BLOCKED** for production compliance certification until a qualified Legal Metrology / regulatory reviewer completes the 14-row sign-off table in `LEGAL_RULE_VERIFICATION_AUDIT.md`.

### 2.2 20-Case Validation Benchmark (`PASS` — `100.0%`)

- **Total Cases Evaluated:** `20` (`R2-01` .. `R2-20`)
- **Exact Classification Matches:** `20/20` (**`100.0%`**)
- **Explanation Completeness:** **`100.0%`**
- **Violation Detection Metrics:**
  - True Positives (`tp`): `8`
  - False Positives (`fp`): `0`
  - False Negatives (`fn`): `0`
  - True Negatives (`tn`): `12`
  - Precision: **`1.0`** (`100.0%`)
  - Recall: **`1.0`** (`100.0%`, threshold `>= 90%`)
  - False Positive Rate: **`0.0`**
- **Manual Review & Uncertainty Cases Verified (`7/7`):** `R2-07`, `R2-12`, `R2-13`, `R2-17` (`MANUAL_CHECK`), `R2-18` (`EVIDENCE_INSUFFICIENT`), `R2-19` (`UNREADABLE`), `R2-16` (`CONFLICT_DETECTED`).

---

## Part 3 — Verification Ledger & GitHub State

| Check | Scope | Command | Result | Status |
| :--- | :--- | :--- | :--- | :--- |
| Targeted R1/R2 upgrade tests | 7 tests (`test_production_quality_upgrade.py`) | `python -m pytest tests/test_production_quality_upgrade.py -q` | `7 passed` (`30.68s`) | **PASS** |
| Complete backend test suite | Full repository test suite | `python -m pytest -q` | `64 passed` (`511.17s`) | **PASS** |
| R1 OCR benchmark | All 37 local genuine photos (16 products + HI/TE probes) | `python eval/evaluate_r1_accuracy.py --no-resume` | `31/36` (`86.11%`), `23/25` (`92.0%` baseline_28) | **PASS** (accuracy) / **BLOCKED** (50-photo target) |
| R2 rule benchmark | All 20 labeled R2 validation cases | `python eval/evaluate_r2_rules.py` | `20/20` (`100.0%`), `precision=1.0`, `recall=1.0` | **PASS** |
| Frontend typecheck & build | React + TypeScript (`frontend/`) | `npm run typecheck && npm run build` | `built in 22.04s` (verified prior to docs-only commit; no frontend files altered since) | **PASS** |
| Live backend health check | Running Uvicorn server (`127.0.0.1:8000`) | `GET /api/v1/health` | HTTP `200`, DB connected, `16` rules, `14` source docs | **PASS** |
