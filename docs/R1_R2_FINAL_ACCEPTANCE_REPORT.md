# Phase 2 requirement matrix

**Latest local results** — [Phase 2 implementation results](PHASE2_IMPLEMENTATION_RESULTS.md).
R1 reached 54/57 development checks with 0/37 images under eight seconds. R2 strict controlled recall remains 3/8.

## Historical matrix at 06b4a0f

20 December 2026. Audit baseline 3279bc7. Verified implementation pushed to origin/main at `140a7781417f6106311c60d17b4bd2589d1ca54a`. Both gates are **BLOCKED**. Test filenames below are relative to backend/tests unless otherwise specified.

| Gate | Implementation | Existing evidence | Gap and required action | Verification | Status |
|---|---|---|---|---|---|
| R1.1 | declaration_service, price_review, EvidenceViewerPage | Six fields plus name, original text and boxes | Verify full-resolution recoveries and protect field roles | test_ocr_and_declarations, test_r1_gate, full report | FAIL |
| R1.2 | quality_gate, preprocessing_service, useQualityGate | Browser retake and replacement | Exercise rotation, clipping and glare as well as blur | test_r1_gate, quality.browser.mjs | PASS |
| R1.3 | evaluate_r1_accuracy, r1_metrics | 37 hashes, 53/57 strict | Collect 13 originals and review all annotations independently | test_r1_gate, r1_eval_report.json | BLOCKED |
| R1.4 | paddle_worker, OCR service and evidence viewer | Rendered Hindi and Telugu 2/2 each | Require verified declarations on physical packs | test_production_quality_upgrade, R1_CAPTURE_13.md | BLOCKED |
| R1 demo | FastAPI inspections and evidence | API plus three real browser evidence views | Check current isolated workflow and browser | test_r1_demo | PASS |
| R1 speed | OCR stages A and B | 5/37 below 8 seconds | Measure full resolution with no cache | evaluate_r1_accuracy --fresh | FAIL |
| R2.1 | mvp_rules_subset, evidence_service | 16 entries, 14 active | Verify scope and commencement, obtain qualified approval | test_knowledge_base, LEGAL_RULE_VERIFICATION_AUDIT.md | BLOCKED |
| R2.2 | evidence_service, EvidenceViewerPage | 20/20 controlled explanations, physical case absent | Verify underlying evidence and limitations | test_rule_engine_unit, evaluate_r2_rules | NOT VERIFIED |
| R2.3 | evaluate_r2_rules | 20 controlled fixtures, eight screening positives | Separate issue recall from generic flags, acquire 20 genuine labels | r2_validation_labels.json | BLOCKED |
| R2.4 | evidence_service, reviewer workflow | Manual review states exist | Check ambiguous fields and overrides | test_r1_r2_compliance, test_reviewer_module | PASS |
| R2 demo | Inspections and rules | No reviewed known-issue original | Obtain one authorized adjudicated case | Original and issue evidence required | BLOCKED |

## R1 evidence

[Per-field, per-image, hardware, timing and error details](R1_FINAL_ACCEPTANCE_REPORT.md) and [machine-readable results](../backend/eval/r1_eval_report.json). 37 hash-unique files, 16 records and 57 product-field checks. 53 correct, three incorrect and one missed. The current development-set score 92.98% exceeds 85%. Independent 50-photo acceptance is **BLOCKED**. Seven corrections and no lost matches against 3279bc7. No changes to ground truth. Sprite price and Parle-G manufacturer are normalized candidates requiring manual review. At least 13 additional originals are needed. Confirm capture provenance for catalogue-style files 18, 24, 27 and 36 and replace any ineligible files.

Speed **FAIL** with zero cache hits. Mean 17.7260 s, median 13.8470 s, P95 52.8343 s, maximum 56.7297 s and 5/37 below eight seconds. Cold 13.8470 s and warm mean 17.8337 s. Earlier mean 16.5141 s.

English, Hindi and Telugu physical field accuracy **NOT VERIFIED**. Hindi and Telugu rendered controls **PASS** at 2/2 each. Obtain independent verification of every visible field and applicability for the current originals and [13 additional views](R1_CAPTURE_13.md).

### Three-product demonstration

**PASS** for uploaded originals. test_r1_demo.py uploaded front, back and side for Parle-G, Haldiram and Bisleri through FastAPI in an isolated database. It checked OCR rows, declaration boxes, findings and original bytes by SHA-256. Chrome opened those three actual scans using tests/browser_demo.py and frontend/evidence.browser.mjs with a local FastAPI server, normal inspector authentication and the built UI. It verified original previews, extracted fields, confidence and rule tabs. No hand-entered values. A physical camera session and Hindi/Telugu display from these packs remain **NOT VERIFIED**.

The three-product calls took 19.68 s, 55.20 s and 63.16 s with 4, 0 and 0 OCR stage hits respectively. These whole-product timings are separate from the per-image benchmark.

## R2 evidence

The [private intake utility](../backend/eval/validate_intake.py) prints empty R1 and R2 templates. Follow the [instructions](R1_CAPTURE_13.md). It validates signed record references, distinct reviewer IDs, duplicate hashes, visibility, regional scripts, rules and target regions. For genuine R2 intake it executes local OCR and the production engine outside MongoDB and records TP, FP, FN or TN. The expected rule, issue, image and region must correspond. The tested validation controls are separate from the genuine benchmark. No genuine issue record was available.

[Legal audit, source chain and approval worksheet](../LEGAL_RULE_VERIFICATION_AUDIT.md). **PASS** for inventory only. 16 entries include 14 distinct active provisions, one deferred e-commerce rule and one superseded entry. All 14 stored Gazette hashes matched. The Rule 6(11) seed now reflects the commencement chain through January 2024. Current consolidated applicability across all categories is **NOT VERIFIED**. Approval is **BLOCKED**. All 14 remain PENDING_LEGAL_REVIEW. Obtain signed, dated review of the exact wording, version, exceptions, product scope, food-law routing, evidence and engine outcomes for each row. Do not promote seed changes into historical decisions.

[Controlled results](../backend/eval/r2_controlled_results.json) are written separately to preserve pre-existing changes in r2_eval_report.json. The [frozen cases](../backend/eval/r2_validation_labels.json) supply declarations, artificial image references and expected classes. The evaluator runs the production function for 14 active rules per case. Only the annotated target is scored, covering eight rule IDs. A supported hit requires a potential issue on the target, matching rule reference, specific issue code and class, text, linked side, region, reason and confidence. Generic missing-text and conflict flags alone earn no issue credit.

| Controlled metric | TP | FP | FN | TN | Precision | Recall | False-positive rate |
|---|---|---|---|---|---|---|---|
| Investigation flags | 8 | 0 | 0 | 12 | 100% | 100% | 0% |
| Evidence-supported issues | 3 | 0 | 5 | 12 | 100% | 37.5% | 0% |

**PASS** for 20/20 exact fixture classifications and 20/20 structural explanation checks. Cases 03, 05 and 14 produced supported indications. Cases 02, 04, 10 and 15 produced missing-text states. Case 16 was a conflict. The strict issue proxy is **FAIL** against 90%. Genuine violation recall, precision, FPR and confusion counts are **NOT VERIFIED** with zero verified violations. No classification accuracy is substituted for recall.

| Target rule | TP | FP | FN | TN | Recall |
|---|---|---|---|---|---|
| LM-PCR-R26-EXEMPT | 0 | 0 | 0 | 2 | NOT APPLICABLE |
| LM-PCR-R6-11 | 0 | 0 | 0 | 3 | NOT APPLICABLE |
| LM-PCR-R6-1A | 1 | 0 | 0 | 0 | 100% |
| LM-PCR-R6-1AA | 0 | 0 | 1 | 2 | 0% |
| LM-PCR-R6-1C | 1 | 0 | 1 | 1 | 50% |
| LM-PCR-R6-1E | 1 | 0 | 2 | 3 | 33.33% |
| LM-PCR-R6-2 | 0 | 0 | 1 | 0 | 0% |
| LM-PCR-R6-4A | 0 | 0 | 0 | 1 | NOT APPLICABLE |

### Genuine issue inventory and demonstration

**BLOCKED**. 0/20 genuine, independently adjudicated labels. No verified known-issue label was available for a real violation demo. Reserve the following intake slots, with no cases credited until verified.

| Slots | Distinct packs to seek | Evidence for independent adjudication |
|---|---|---|
| 01 through 04 | Retail price indications | Complete price panels and all sides, no actual selling-price inference |
| 05 through 08 | Quantity declarations | Unit, qualifiers and package context, no physical fill inference |
| 09 through 11 | Non-food manufacturer or packer | Role, operator, address and scope |
| 12 through 14 | Imported retail packs | Origin, import status and release stage |
| 15 through 17 | Consumer care | Complete contact block and alternative disclosure channels |
| 18 through 20 | Unit sale price | Quantity, price basis and adjudicated exception checks |

For each secure publication and evaluation permission, record case ID, original hash, product, category, provenance, side, region, transcription and supporting records. Freeze the reviewer's signed expected issue, rule and applicability before OCR. Record prediction, reference, explanation, evidence, manual disposition and detection outcome. Show the first verified example through upload, extraction, rule assessment and human review. Missing OCR alone is insufficient.

### Regression evidence

- **PASS**. Isolated complete backend suite, 114 passed, 21 warnings, 366.33 s. This includes the authorized snapshot test after regeneration, manufacturer corroboration, title and price checks, duplicate crop handling, safety gates, intake validation, rejection scoring, issue identity and reviewer tests.
- **PASS**. R2 safety tests cover missing, low, medium and strong confidence, conflict handling, linked evidence, quantity trust, package exceptions, original document digests, rule dates and the Rule 11(4) manual route. Price, unit price and manufacture date use a minimum 88% confidence floor and other fields at least 85%, subject to configured thresholds. These thresholds only trigger review.
- **PASS**. Two frontend tests, TypeScript typecheck and Vite build (17.64 s, large chart chunk warning). Chrome verified the R1 summary and single and batch retakes using intercepted TestClient responses. The batch test preserved a readable back while replacing an unreadable front. The separate three-product demonstration used original photographs and real API responses.
