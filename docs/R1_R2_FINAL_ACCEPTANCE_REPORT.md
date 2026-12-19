# R1 and R2 acceptance review, 19 December 2026

**Current R1 status** is [BLOCKED in the latest R1 report](R1_FINAL_ACCEPTANCE_REPORT.md). The 37-image full run measured 40/57 (70.18%). The following historical 45/57 result is retained for comparison.

This review supersedes earlier benchmark summaries for extraction commit 56a007c and screening audit 55021df. Both were pushed to GitHub main from baseline ed4523e. The screening output requires human review.

## R1 historical baseline

| Gate | Result | Evidence |
|---|---|---|
| Local integrity | PASS | 37 distinct SHA-256 values matched originals across 16 product records. All 40 raw inspection files matched known hashes. Chat attachments and derived images excluded. |
| 50 genuine, publishable, independently annotated originals | BLOCKED | At least 13 more originals needed. Internal evaluation permission does not establish publication rights. Obtain provenance and rights for existing samples too. |
| Independent annotation | NOT VERIFIED | 57 supplied product-field values, up from 36. Zero newly signed independent checks. Confirm source links, package roles, total vs promotional weight and exact wording. |
| 85% on available checks, strict | FAIL | 45/57 (78.95%), 12 mismatches, zero misses. Baseline 28 photos 37/45 (82.22%). |
| 85% independent 50-photo result | BLOCKED | No estimate extrapolated. |
| English, Hindi and Telugu physical field accuracy | NOT VERIFIED | No independent language labels per declaration. A Devanagari edge fragment is insufficient. No confirmed Telugu panel. |
| Controlled script probes | PASS | Hindi 2/2 and Telugu 2/2 rendered checks only. |

### Reproducible scoring

With authorised originals restored to manifest paths, run `python eval/evaluate_r1_accuracy.py --no-resume` from backend. The run checked file hashes, rebuilt declarations and used 76 OCR-stage cache hits with zero misses. See [run metadata and predictions](../backend/eval/r1_eval_report.json). A missing original stops scoring. The run signature covers manifest, pipeline, extraction and evaluator bytes and package versions. Local model weights have no independent historical attestation.

Count one nonempty reference per product and field across all sides. Count incorrect and missing predictions in the denominator. Compare complete phone digits, normalized dates, full case-folded name token multisets and remaining values including units after whitespace removal. The older approximate method accepts partial names and scored 55/57 (96.49%). This is diagnostic only. No confidence scores contribute to accuracy.

| Field | Correct / scored | Accuracy |
|---|---:|---:|
| product_name | 6/15 | 40.0% |
| manufacturer_name | 8/10 | 80.0% |
| net_quantity | 11/11 | 100.0% |
| consumer_care_phone | 7/8 | 87.5% |
| mrp | 7/7 | 100.0% |
| unit_sale_price | 3/3 | 100.0% |
| mfg_pack_date | 3/3 | 100.0% |

Haldiram now matches in reversed token order. Bisleri recovered 1800-121-1007 from the original back row without changing raw OCR. Lay's 13 still reads 1800224024 instead of 1800224020 and both 13 and 16 have incomplete names. A phone read from a different pack cannot resolve that disagreement. Strict scoring also rejects partial or expanded names on 01, 04, 05, 06, 11, 12 and 15, and manufacturer differences on 01 and 05. Review shortened references independently before changing them.

### Acquisition handoff

Send original camera files privately with the following IDs. Each row group must show one physical pack from distinct angles. Require capture owner, date, product, category, side, explicit evaluation and publication consent, and SHA-256. Avoid faces and other personal information. Reject reshoots of the same view, crops and generated packaging.

| IDs in order | Product | Views in order |
|---|---|---|
| 38, 39, 40 | Hindi/English edible oil | Front identity and quantity, rear operator and care, side price and lot |
| 41, 42, 43 | Hindi biscuits | Front Devanagari name, rear Hindi declarations, side stamp and unit price |
| 44, 45, 46 | Telugu grain or dal | Front Telugu name, rear Telugu declarations, side price and date |
| 47, 48 | Snack pouch | Front name and weight, back with crimp price, date and contact |
| 49, 50 | 1 L water | Front volume, back with neck stamp and contact |

Use prefix R1-IMG-. Before seeing predictions, a second person must transcribe every visible name, price, quantity, manufacturer/packer, date, care detail and unit price with image ID, side, language, reviewer and date. Preserve original script separately from translations. Track unreadable, unavailable and inapplicable declarations separately with reasons and retain every product. Reconcile discrepancies before freezing the labels.

## R2

- **PASS** for 14 active rule branches and 14 local Gazette hashes. One deferred and one superseded entry are excluded. **NOT VERIFIED** for 12 applicable checks on a single package or full current consolidation. The 20 fixtures target eight distinct rule IDs. See [official sources, exceptions and decision sheet](../LEGAL_RULE_VERIFICATION_AUDIT.md).
- **PASS** for the 90% controlled detection gate. All 20 expected and actual classes agree. The eight positive labels comprise four NOT_DETECTED, three POTENTIAL_ISSUE and one CONFLICT_DETECTED. TP 8, FN 0, FP 0, TN 12. Recall 8/8, precision 8/8 and false-positive rate 0/12. These are investigation flags. Missing OCR alone cannot establish a violation.
- **PASS** for manual checks 07, 12, 13, 17, insufficient evidence 18, unreadable 19 and conflict 16. Low confidence 61 and 32 led to manual and unreadable outcomes. **PASS** for six required explanation keys on 20/20. **NOT VERIFIED** for complete original-photo and side attribution across all findings because these are controlled fixtures. See [per-case results](../backend/eval/r2_eval_report.json).
- **BLOCKED** for qualified approval. All 14 remain PENDING_LEGAL_REVIEW. Qualified counsel must resolve commencement dates and food exceptions, review evidence and rule logic, sign and date each decision and record their credentials. No automatic approvals.

## Regression evidence

Targeted checks **PASS** for eight quality tests, 22 rule and OCR tests and the new Bisleri regression. Full isolated backend run **FAIL** with 65 passes and one fresh-install default assertion affected by the explicit development seed override. Isolated retry with that override removed **PASS** (1/1). No frontend changes retained. No full-suite repeat.
