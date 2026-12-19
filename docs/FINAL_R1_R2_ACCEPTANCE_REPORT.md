# NYAYA VISION — Final R1 & R2 Technical Acceptance Report

**Evaluation Date:** 2026-12-19  
**Pipeline Fingerprint:** `c69545523d14333e` *(SHA-256 bound to `preprocessing_service.py`, `ocr_service.py`, `PP-OCRv4`, and `EasyOCR hi+en/te+en`)*  
**System Positioning:** AI-assisted Legal Metrology field inspection support system (preliminary screening only; does not issue government certification or replace qualified human legal adjudication).

---

## A. R1 Summary — Label Extraction from Genuine Product Photos

- **Target Dataset Scope:** Minimum `50` unique genuine packaged commodity photos across supported food categories.
- **Unique Genuine Photos Verified on Disk (SHA-256):** **`37` unique photos** representing **`16` products** (`12` baseline products / `28` photos + `4` extended genuine products / `9` photos).
- **Missing Genuine Photos:** **`13` photos** (`BLOCKED` — zero synthetic/AI images fabricated to pad the set). See `missing_image_acquisition_list` in `backend/eval/r1_dataset_manifest.json`.
- **Total Independently Annotated Field Checks:** **`36`** (`25` in `baseline_28`; `11` in `extended_37`).
- **Extraction Outcome Breakdown:**
  - **Correct (`matched`):** **`28`**
  - **Incorrect (`predicted != expected`):** **`6`**
  - **Missed (`predicted == None`):** **`2`**
- **Overall Field-Level Accuracy:**
  - **All 37 genuine photos / 16 products:** **`77.78%` (`28 / 36`)** — **Status: `FAIL` against the `>= 85.0%` acceptance threshold.**
  - **Original 28-photo baseline (12 products):** **`84.00%` (`21 / 25`)**.
  - *(Note: Retake quality detector honestly flagged `2` genuine images with glare/tilt/low contrast.)*

### Per-Field Extraction Accuracy (`backend/eval/r1_eval_report.json`)

| Field Key | Evaluated | Matched | Incorrect | Missed | Accuracy |
|---|---|---|---|---|---|
| `manufacturer_name` | 7 | 7 | 0 | 0 | **100.00%** |
| `net_quantity` | 6 | 6 | 0 | 0 | **100.00%** |
| `unit_sale_price` | 1 | 1 | 0 | 0 | **100.00%** |
| `mfg_pack_date` | 1 | 1 | 0 | 0 | **100.00%** |
| `mrp` | 4 | 3 | 0 | 1 | **75.00%** |
| `product_name` | 14 | 9 | 5 | 0 | **64.29%** |
| `consumer_care_phone` | 3 | 1 | 1 | 1 | **33.33%** |
| **Total** | **36** | **28** | **6** | **2** | **77.78%** |

### Per-Product Accuracy & Cold Latency Summary

| Product ID | Tier | Images | Matched | Accuracy | Mean OCR Conf | Cold Preprocess | Cold OCR | Rule Engine | Cold Total |
|---|---|---|---|---|---|---|---|---|---|
| `R1-PROD-01-PARLEG` | baseline_28 | 3 | 2/2 | 100.00% | 82.54% | 6,090.6 ms | 73,348.1 ms | 0.9 ms | 79,439.6 ms |
| `R1-PROD-02-HALDIRAM` | baseline_28 | 3 | 2/3 | 66.67% | 82.91% | 5,881.9 ms | 45,082.7 ms | 1.5 ms | 50,966.1 ms |
| `R1-PROD-03-DABURRED` | baseline_28 | 3 | 1/2 | 50.00% | 85.08% | 4,335.7 ms | 61,357.4 ms | 9.2 ms | 65,702.3 ms |
| `R1-PROD-04-BISLERI` | baseline_28 | 3 | 2/3 | 66.67% | 82.85% | 7,899.4 ms | 50,119.3 ms | 16.8 ms | 58,035.5 ms |
| `R1-PROD-05-MYSORESANDAL` | baseline_28 | 2 | 2/2 | 100.00% | 85.80% | 4,963.6 ms | 25,246.9 ms | 2.7 ms | 30,213.2 ms |
| `R1-PROD-06-RAGICHEELA` | baseline_28 | 2 | 6/6 | 100.00% | 83.77% | 4,626.0 ms | 92,731.0 ms | 3.2 ms | 97,360.2 ms |
| `R1-PROD-07-LAYS` | baseline_28 | 1 | 2/2 | 100.00% | 89.56% | 1,640.4 ms | 23,274.5 ms | 1.9 ms | 24,916.8 ms |
| `R1-PROD-08-ACTII` | baseline_28 | 2 | 1/1 | 100.00% | 75.43% | 1,261.0 ms | 33,875.8 ms | 3.1 ms | 35,139.9 ms |
| `R1-PROD-09-CHOCOS` | baseline_28 | 2 | 1/1 | 100.00% | 73.63% | 1,395.0 ms | 68,168.9 ms | 1.9 ms | 69,565.8 ms |
| `R1-PROD-10-YIPPEE` | baseline_28 | 2 | 1/1 | 100.00% | 83.00% | 1,401.8 ms | 53,876.7 ms | 1.9 ms | 55,280.4 ms |
| `R1-PROD-11-CEREGROW` | baseline_28 | 3 | 0/1 | 0.00% | 76.51% | 1,626.8 ms | 75,942.4 ms | 1.5 ms | 77,570.7 ms |
| `R1-PROD-12-MARIEGOLD` | baseline_28 | 2 | 1/1 | 100.00% | 73.60% | 947.2 ms | 46,149.5 ms | 1.6 ms | 47,098.3 ms |
| `R1-PROD-13-LAYS-HOTCHIPS` | extended_37 | 3 | 1/4 | 25.00% | 78.03% | 3,793.5 ms | 48,046.4 ms | 2.1 ms | 51,842.0 ms |
| `R1-PROD-14-SPRITE-250ML` | extended_37 | 3 | 3/3 | 100.00% | 68.80% | 6,815.7 ms | 87,986.8 ms | 17.2 ms | 94,819.7 ms |
| `R1-PROD-15-DESINUTRI-KHICHDI` | extended_37 | 2 | 3/3 | 100.00% | 81.09% | 2,310.5 ms | 49,556.7 ms | 2.1 ms | 51,869.3 ms |
| `R1-PROD-16-LAYS-HOTCHIPS-FRONT` | extended_37 | 1 | 0/1 | 0.00% | 70.16% | 1,380.9 ms | 23,553.2 ms | 7.6 ms | 24,941.7 ms |

### English, Hindi & Telugu OCR Capabilities & Measured Results

- **English / Latin (`PP-OCRv4` local ONNX):** `37` genuine photos evaluated; `77.78%` field-level accuracy (`28/36`).
- **Hindi Devanagari (`EasyOCR hi+en`):** Controlled rendered label probe (`अधिकतम खुदरा मूल्य: ₹ 45.00`, `शुद्ध मात्रा: 200 ग्राम`) -> `dominant_script: devanagari`, `mean_ocr_confidence: 62.55%`, extracted `MRP: INR 45.00` & `Net Quantity: 200 g` (`2/2` matched). Automated pytest regression (`test_multilingual_hindi_and_telugu_ocr_extraction`) passes cleanly. *Real genuine product photo benchmarks for Hindi-only declarations remain `BLOCKED` pending real Hindi/Telugu package uploads.*
- **Telugu + Mixed Script (`EasyOCR te+en`):** Controlled rendered label probe (`గరిష్ట చిల్లర ధర MRP ₹ 45.00`, `నికర బరువు Net Wt: 200 గ్రా`) -> `dominant_script: mixed` (`latin`, `telugu`), `mean_ocr_confidence: 46.41%`, extracted `MRP: INR 45.00` & `Net Quantity: 200 g` (`2/2` matched).

### Performance Optimization Results — Cold vs. Hash-Cached Same-Workload Timing (`37` Images / `16` Products)

| Workload Metric (Exact Same 37 Images) | Cold Uncached (`hits: 0, misses: 74`) | Warm Content-Addressed Cache (`hits: 74, misses: 0`) | Speedup |
|---|---|---|---|
| **Total Wall-Clock Time** | `1,068.89 s` | **`62.36 s`** | **`17.1x`** |
| **OCR Average / Product** | `62,846.5 ms` | **`222.2 ms`** | **`282.8x`** |
| **OCR Average / Image** | `27,176.9 ms` | **`96.1 ms`** | **`282.8x`** |
| **Live 3-Image SSE Stream (`pipeline_started` -> `pipeline_completed`)** | `~50s` cold | **`1,299.4 ms` (`1.30s`)** warm (`NYV-20261219-D34B4D`) | Live verified |

Cache keys strictly bind `(preprocessed_bytes_sha256, side, dimensions, geometry, SHA-256(preprocessing_service.py + ocr_service.py))`, so code modifications automatically invalidate prior cache entries (`test_ocr_versioned_hash_cache_and_invalidation`).

---

## B. R2 Summary — Explainable Compliance Rules & Source Verification

- **Official Source Corpus Examined:** All `14` official Government Gazette PDFs (`01_PCR_2011_Principal.pdf` through `14_PCR_2026_4th_Amendment_RedGreenDot.pdf`) preserved locally in `backend/app/knowledge_base/sources/`.
- **Rule Records Audited (`LEGAL_RULE_VERIFICATION_AUDIT.md`):** **`16` rule entries** (`14` currently effective active rules + `1` deferred rule `LM-PCR-R6-10A` effective `2027-07-01` + `1` omitted historical guard `LM-PCR-R5-OMITTED`).
- **Source-Verified by Engineering Audit:** `14 / 14` active rules traced to exact Gazette PDF, notification number, publication date, effective date, page reference, exemptions, and FSSAI vs Legal Metrology boundaries.
- **Applicability-Verified in Rule Engine:** `14 / 14` active checks plus effective-date / omission guards verified (`>= 12` distinct applicable checks requirement satisfied technically).
- **Rules Retaining `PENDING_LEGAL_REVIEW`:** **`14 / 14` active rules**.
- **Rules Approved by Qualified Legal Professional (`APPROVED_BY_QUALIFIED_REVIEWER`):** **`0 / 14`** (**`BLOCKED`** pending qualified human legal counsel sign-off).
- **Controlled 20-Label R2 Validation (`backend/eval/evaluate_r2_rules.py`, `backend/eval/r2_eval_report.json`):**
  - Exact Classification Matches: **`20 / 20` (`100.0%`)**
  - Explanation Completeness: **`100.0%`**
  - Violation Metrics: `TP = 8`, `FP = 0`, `FN = 0`, `TN = 12`
  - **Precision:** **`1.0`** | **Recall:** **`1.0`** | **False Positive Rate:** **`0.0`**
  - `all_rules_pending_legal_review`: **`true`**
  - *(Safeguard note: Controlled synthetic-label benchmark proves deterministic rule-engine classification behavior; it is NOT proof of real-world legal adjudication.)*

---

## C. Engineering & Runtime Validation Summary

- **Complete Backend Test Suite (`pytest -q`):** **`60 passed`**, `0 failed`, `0 skipped` (`878.42s`) run AFTER all final edits, including:
  - `tests/test_evidence_viewer.py` (`PASSED`)
  - `tests/test_production_quality_upgrade.py` (`6/6 PASSED`: genuine Lays/Sprite regressions, evidence non-fabrication, dashboard/filter KPI consistency, Hindi+Telugu OCR extraction, Dabur/Parle-G/nutrition-block regressions, and versioned hash cache + invalidation)
- **Frontend Production Build (`npm run typecheck && npm run build`):** `PASSED` (`tsc --noEmit` + Vite `2067` modules built cleanly in `21.06s`; zero frontend code edited afterward).
- **Live Server & Database Health (`http://127.0.0.1:8000/api/v1/health` & `http://localhost:5173/`):**
  - Backend: `{"status": "ok", "database": "connected", "legal_rules_count": 16, "source_documents_count": 14}`
  - Frontend: `HTTP 200`, Login UI verified visually in [final_step_2.png](file:///C:/Users/vanip/.gemini/antigravity/brain/b4d125f8-4361-4db2-b917-8738a4fbd25e/browser_evidence/26d4ae1b-366c-4b4d-9260-a960798dd9f4/final_step_2.png)
- **Live End-to-End API + SSE Workflow (`http://localhost:5173/api/v1` proxy):** Verified Inspector login, Dashboard KPIs (`15` inspections), 3-photo live scan init + full SSE pipeline stream (`1,299.4 ms`), `14` preliminary evidence findings (`14` `PENDING_LEGAL_REVIEW`), PDF generation (`7,122,851` bytes), Reviewer Queue (`15` accessible), and Viewer NYAYA SAHAYAK chat response (`PASSED`), with isolated test record cleanly removed afterward.
- **Database Integrity Invariants Confirmed:** `non_test` inspections = `15`, preserved `is_sample_batch` records = `3`, protected Lays `NYV-20261209-6278DF` untouched, active `PENDING_LEGAL_REVIEW` rules = `14`.
- **Automated Chrome UI Interaction Status:** Built-in browser webview bridge (`26d4ae1b-366c-4b4d-9260-a960798dd9f4`) timed out (`WEBVIEW_ACTION_TIMEOUT`) after `http://localhost:5173/` loaded cleanly; multi-step UI DOM interactions were **not verified in live Chrome webview** on this final pass (live HTTP+SSE flows through Vite proxy were verified instead).

---

## D. Outstanding Blockers

| Blocker | Exact Requirement | Reason Incomplete | Evidence | Action Required | Human Input Needed |
|---|---|---|---|---|---|
| **B1 — Missing 13 Genuine Photos** | Minimum `50` unique genuine annotated packaged commodity photographs across supported categories | Only `37` unique SHA-256 genuine photos (`16` products) exist in the repository; fabricating/AI-generating 13 photos is strictly prohibited | SHA-256 disk inventory & `backend/eval/r1_dataset_manifest.json` (`unique_genuine_photos_verified: 37`, `missing_genuine_photos: 13`) | Capture/supply `13` additional genuine photos per `missing_image_acquisition_list` (Edible Oils, Biscuits, Cereals, Snacks, Water) with ground-truth annotations | **Yes** |
| **B2 — R1 Overall Field Accuracy (`77.78%` vs `>=85%`)** | Achieve `>= 85%` field-level accuracy across the prescribed genuine evaluation set | Curved/glared chip bags and torn curved bottle labels produced `6` misreads + `2` misses (`product_name` stylized text/generic descriptor mismatch & torn/occluded `1800-121-1007` on Bisleri, obscured ₹10 corner badge on Lay's) | `backend/eval/r1_eval_report.json` (`28/36 = 77.78%`, `8` documented failure cases; `21/25 = 84.0%` on 28-photo subset) | Capture flatter/sharper close-up statutory-panel photos (`Bisleri` back, `Lay's` MRP badge) & collect the 13 missing genuine samples (plus Hindi/Telugu genuine packs) | **Yes** |
| **B3 — Qualified Legal Review Sign-Off** | Legal rule verification & approval by a qualified legal professional (`APPROVED_BY_QUALIFIED_REVIEWER`) | AI Gazette audit cannot legally certify provisions; all `14` active rules intentionally remain `PENDING_LEGAL_REVIEW` | `LEGAL_RULE_VERIFICATION_AUDIT.md` & MongoDB `legal_rules` (`14/14 PENDING_LEGAL_REVIEW`) | Legal counsel reviews Section 4 Sign-Off Register & records approval/amendments | **Yes** |
| **B4 — Chrome Webview Bridge Timeout** | End-to-end interactive Chrome DOM click/upload verification on `http://localhost:5173/` | Built-in webview action bridge hung for `60s` on `Sign In` after rendering login page | Subagent `26d4ae1b-366c-4b4d-9260-a960798dd9f4` (`final_step_2.png` + `WEBVIEW_ACTION_TIMEOUT`) | Manually verify or re-run headless browser check in clean desktop Chrome session; backend/Vite live API+SSE stack already verified | Optional |

---

## E. Final R1 & R2 Acceptance Matrix

| Acceptance Criterion | Status | Verified Metric / Evidence |
|---|---|---|
| Genuine Image Dataset (`>= 50` unique SHA-256 photos) | **BLOCKED** | `37 / 50` verified (`13` missing real photographs; never fabricated) |
| R1 Field-Level Extraction Accuracy (`>= 85%`) | **FAIL** | `77.78%` (`28 / 36`) overall on 37 photos (`84.0%` / `21 / 25` on 28-photo baseline); `100%` on `manufacturer_name`, `net_quantity`, `unit_sale_price`, `mfg_pack_date` |
| Hindi Devanagari & Telugu Local OCR Support | **PASS** | `EasyOCR (hi+en, te+en)` installed; `2/2` on both Devanagari & Telugu rendered probes + pytest regression passed *(real field photo sample still needed under B1)* |
| Duplicate Detection & Code-Versioned OCR Caching | **PASS** | `282.8x` OCR speedup (`27,176.9 ms` -> `96.1 ms/img`; `1,068.89s` -> `62.36s` wall) with automatic hash+code invalidation (`pytest` verified) |
| R2 Gazette Rule Source & Applicability Audit (`>= 12` checks) | **PASS** | `14` active rules + `2` deferred/omitted guards audited against all `14` Gazette PDFs (`LEGAL_RULE_VERIFICATION_AUDIT.md`) |
| R2 Controlled 20-Label Validation Benchmark | **PASS** | `20 / 20` (`100.0%` accuracy, `precision: 1.0`, `recall: 1.0`, `FPR: 0.0`, `explanation_completeness: 100%`) |
| Qualified Legal Counsel Rule Approval (`VERIFIED` Status) | **BLOCKED** | `0 / 14` approved (`14 / 14` strictly retained as `PENDING_LEGAL_REVIEW` until human counsel sign-off) |
| Backend Regression & Test Suite (`60` tests) | **PASS** | `60 passed, 0 failed, 0 skipped` (`878.42s`) after all final edits |
| Frontend Build & Live Full-Stack Health (`HTTP + SSE`) | **PASS** | `tsc --noEmit` + Vite `vite build` passed; live `http://localhost:5173/api/v1` SSE (`1,299.4 ms`), PDF (`7.12 MB`), Reviewer & NYAYA SAHAYAK verified |
| Automated Interactive Browser DOM Verification | **NOT VERIFIED** | Login page rendered (`final_step_2.png`), but built-in webview bridge timed out (`WEBVIEW_ACTION_TIMEOUT`) on form submit |
