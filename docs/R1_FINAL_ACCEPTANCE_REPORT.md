# R1 Phase 2 acceptance

**BLOCKED**. Open **R1 Evaluation** at `/r1` as Inspector, Reviewer or Administrator. The Evidence Viewer also shows the last full report separately from the four inspection confidence measures. Only aggregate results are available from the authorised summary API. The private fixture and OCR cache stay local.

| Criterion | Measured result | Required | Status |
|---|---|---|---|
| Original photos | 37 SHA-256 distinct images, 16 product records | 50 genuine photos with independent annotations | BLOCKED |
| Strict reference accuracy | 40/57 (70.18%), 15 incorrect, 2 missed | At least 85% | FAIL |
| Independent acceptance accuracy | 0 checks have independent review metadata | Complete reviewed reference set | BLOCKED |
| Processing | 4/37 below 8 seconds, 33 at or above 8 seconds | Every image below 8 seconds | FAIL |
| English | Latin OCR present, independent language labels absent | Verified field accuracy | NOT VERIFIED |
| Hindi | Controlled probe 2/2 | Genuine physical declarations | NOT VERIFIED |
| Telugu | Controlled probe 1/2 in full run | Genuine physical declarations | NOT VERIFIED |
| Retake | Local blurred snack packet excluded, replacement preview tested in both modes | Stop before OCR | PASS |
| Three products | API upload, extraction, evaluation and original retrieval for three packs | Three-product API demo | PASS |
| Camera demonstration | No physical camera session recorded | Live camera demonstration | NOT VERIFIED |
| Gemini | Off by default, timeout and fallback exercised with a test double | Live visual review | NOT VERIFIED |

## Evidence and denominator

[Full run](../backend/eval/r1_eval_report.json) with pipeline fingerprint `9023141d071ea244` and 16 completed product records. The matching manifest and all 37 input hashes were checked. The full result decreased from the earlier 45/57. This report preserves actual output, including errors, before subsequent targeted adjustments. Overall accuracy on the latest code is **NOT VERIFIED**. No second full run was started.

One check per supplied nonempty product-field reference after multi-side consolidation. The denominator includes wrong predictions and missing predictions. Names require equal complete token multisets after case folding, digits in phones must all match, dates compare canonical components and quantities retain unit, basis and decimal precision. The old approximate metric has no role in acceptance. OCR confidence only describes a recognition estimate.

Of 112 core product-field slots, 55 lack reference or disposition. No independently signed exclusions for NOT_APPLICABLE, UNREADABLE or INSUFFICIENT_EVIDENCE were supplied. An unreadable prediction against a known applicable reference stays in the denominator. Original product reference values and the review checklist are in the [manifest](../backend/eval/r1_dataset_manifest.json). Review company roles, abbreviated brand names, package provenance and rights before signing. A photo hash alone cannot authenticate a photograph.

| Field | Correct | Incorrect | Missed | Accuracy |
|---|---:|---:|---:|---:|
| manufacturer_name | 6/10 | 3 | 1 | 60.0% |
| product_name | 5/15 | 10 | 0 | 33.33% |
| consumer_care_phone | 8/8 | 0 | 0 | 100.0% |
| net_quantity | 11/11 | 0 | 0 | 100.0% |
| mfg_pack_date | 3/3 | 0 | 0 | 100.0% |
| mrp | 4/7 | 2 | 1 | 57.14% |
| unit_sale_price | 3/3 | 0 | 0 | 100.0% |

## Performance

Windows CPU, Intel Core i5-1235U, Python 3.13.5. One uncached sequential pass from reading and decoding the local file to serializing per-image declarations. HTTP transfer, MongoDB and rule evaluation are outside these timings. The benchmark does include preprocessing, storage, model startup, retries, extraction and serialization. No Gemini requests were made. This is a lower bound on the complete user-facing workflow.

- First image 14.7243 s. Across 37 images the mean was 25.3266 s with mean OCR wall time of 24.0598 s and preprocessing of 0.9045 s.
- Remaining 36 images averaged 25.6211 s, median 18.0662 s and nearest-rank P95 65.2701 s. Four were below 8 seconds. This group includes fallback and worker restarts.
- Native detection and recognition were recorded on 31 images. The remaining six used the ONNX fallback. The slowest was image 16 at 73.153 s. The native worker can time out and fall back, and low-yield images trigger further orientation, regional and small-print passes. Summing detector and recognizer times alone omits these costs.
- The [six-image diagnostic](../backend/eval/r1_latency_probe.json) tested an experimental crop order. It lost the Bisleri number, so that reordering was reverted. Original-row currency review recovered INR 42 on image 14 and vertical column alignment recovered INR 75 on 23. The pre-fix full report still includes those failures. Inspect possible currency-glyph errors on 34 and company attribution on 30 and 36 manually.
- [Follow-up measurements](../backend/eval/r1_latency_targeted.json) bypassed both OCR caches and used fresh input preparation. Image 11 recovered the complete phone in 49.2509 s, image 29 recovered the flavour and brand in 10.9618 s and image 31 recovered the complete phone in 25.3644 s. These are individual checks, not an adjusted dataset score. Refinement alone took 31.7346 s on 11 and 9.1681 s on 29. A speed improvement across the full dataset remains NOT VERIFIED.
- A separate API demo using cached OCR took 5.02 s for Parle-G, 17.82 s for Haldiram and 7.45 s for Bisleri, three surfaces each. These timings do not enter the fresh latency calculation.

| Image | Native detection ms | Native recognition ms | OCR wall ms | Complete local ms |
|---|---:|---:|---:|---:|
| R1-IMG-01 | 614.7 | 1854.4 | 13669.5 | 14724.3 |
| R1-IMG-02 | 546.1 | 469.2 | 30843.7 | 31919.4 |
| R1-IMG-03 | 352.0 | 3400.0 | 15495.0 | 16465.6 |
| R1-IMG-04 | 592.5 | 404.4 | 31567.0 | 32662.1 |
| R1-IMG-05 | 451.3 | 4108.9 | 13248.1 | 20901.7 |
| R1-IMG-06 | 633.2 | 2251.7 | 14416.5 | 15756.2 |
| R1-IMG-07 | 383.4 | 1179.7 | 5602.5 | 6082.0 |
| R1-IMG-08 | - | - | 63076.8 | 65270.1 |
| R1-IMG-09 | - | - | 12012.3 | 12492.0 |
| R1-IMG-10 | 456.9 | 1964.5 | 21470.9 | 22069.7 |
| R1-IMG-11 | 795.2 | 1646.4 | 51685.5 | 55781.7 |
| R1-IMG-12 | 426.4 | 2437.9 | 12808.4 | 14053.9 |
| R1-IMG-13 | 525.5 | 399.6 | 3143.8 | 4025.9 |
| R1-IMG-14 | 528.9 | 4558.5 | 16400.5 | 17563.1 |
| R1-IMG-15 | 754.3 | 1834.7 | 20235.2 | 21278.5 |
| R1-IMG-16 | - | - | 70864.6 | 73153.1 |
| R1-IMG-17 | - | - | 49827.9 | 50830.8 |
| R1-IMG-18 | 569.6 | 1192.9 | 14766.9 | 14950.1 |
| R1-IMG-19 | 260.5 | 2432.2 | 9953.3 | 10143.0 |
| R1-IMG-20 | 533.8 | 2111.2 | 12689.5 | 12996.5 |
| R1-IMG-21 | 438.0 | 13746.3 | 56191.3 | 56578.1 |
| R1-IMG-22 | 694.0 | 1712.0 | 13487.6 | 13811.6 |
| R1-IMG-23 | 1035.0 | 9575.5 | 47314.0 | 47879.5 |
| R1-IMG-24 | 826.4 | 984.6 | 5651.7 | 5857.0 |
| R1-IMG-25 | 682.7 | 4592.9 | 18774.8 | 19364.2 |
| R1-IMG-26 | 462.7 | 9716.8 | 21411.1 | 21608.3 |
| R1-IMG-27 | 596.4 | 1692.9 | 5064.5 | 5262.2 |
| R1-IMG-28 | - | - | 49195.9 | 49527.0 |
| R1-IMG-29 | - | - | 27461.2 | 28221.4 |
| R1-IMG-30 | 449.7 | 1686.9 | 34728.9 | 36048.8 |
| R1-IMG-31 | 394.8 | 4658.4 | 35857.9 | 40252.3 |
| R1-IMG-32 | 408.0 | 136.1 | 14328.3 | 16621.9 |
| R1-IMG-33 | 320.8 | 102.1 | 15272.8 | 16849.8 |
| R1-IMG-34 | 278.0 | 81.5 | 13799.7 | 15823.7 |
| R1-IMG-35 | 1315.6 | 981.4 | 13489.1 | 14125.0 |
| R1-IMG-36 | 395.1 | 7848.1 | 17710.4 | 18058.3 |
| R1-IMG-37 | 515.4 | 295.2 | 16695.0 | 18074.1 |

## Setup and reproducibility

Install the regular project per [SETUP](../SETUP.md). To enable the native worker on Windows, run from backend in PowerShell with Python 3.13.

```powershell
python -m venv .venv-paddle
.\.venv-paddle\Scripts\python.exe -m pip install -r requirements-paddle.txt
.\.venv-paddle\Scripts\python.exe app/services/paddle_worker.py --prepare
```

Use the corresponding bin/python executable on Linux. The isolated worker uses PaddleOCR 3.8.0 and PaddlePaddle 3.2.2 CPU. PP-OCRv5 mobile detection and English recognition run first, with Devanagari PP-OCRv5 and Telugu PP-OCRv3 on weak rows or explicit language requests. See [Paddle model list](https://www.paddleocr.ai/latest/en/version3.x/module_usage/text_recognition.html). Local RapidOCR supports retries and fallback. A successful preflight starts the worker. Restart FastAPI after installing the models or changing configuration. Retained raw images and an in-memory cache of up to six prepared inputs are separate. Stage locks serialize duplicate work. Workers, candidate crops, declaration code, model files, language settings and image digests participate in cache invalidation.

Optional visual review requires a free-tier project, permission to transmit the candidate region, and `R1_GEMINI_ENABLED=true` with `GEMINI_API_KEY` in backend/.env only. The default model is configurable using `R1_GEMINI_MODEL`. The service sends one uncertain crop with a candidate to the [structured output API](https://ai.google.dev/gemini-api/docs/structured-output). It can return an advisory role and support label only. A failed call leaves local results intact. The app cannot verify billing configuration.

Run `python eval/evaluate_r1_accuracy.py --no-resume` only when a new full evaluation is due with authorised originals restored. For cold measurements use `--fresh` instead. Use `python eval/r1_latency_probe.py 11 29 31` for the targeted profile. The profile only prints field predictions locally and saves timings. The full report stores field comparisons and file references without copying images. For browser checks run `npm run build`, `npm run test:r1`, then set R1_BLUR_FIXTURE to a private unreadable file and run `npm run test:r1:browser` in frontend with Chrome installed. The browser uses local intercepted routes and real TestClient preflight responses. The demo test requires a separately seeded database with prefix r1_validation_. Keep inspection data out of the evaluation manifest.

## Acquisition and sign-off

Use the [13-photo capture list](R1_R2_FINAL_ACCEPTANCE_REPORT.md#acquisition-handoff). Require original identity, non-duplicate views, publication permission, signed independent verification and per-field language metadata for every product. Keep currently unlabelled values separate until verified.

## Regression verification

- **PASS** for the affected backend tests across two runs. Initially 51 passed and one low-resolution advisory test failed. After restoring the nonblocking recommendation, the failed test and 20 R1 gate tests passed in 15.76 seconds. The full set was not repeated.
- **PASS** for frontend typecheck, production build (16.26 seconds, chart chunk size warning), R1 unit checks and browser checks for the report and both retake workflows.
- **PASS** for the functional three-product API test in an isolated database. Three-side calls with zero OCR cache hits took 33.85 seconds for Parle-G, 48.14 seconds for Haldiram and 8448.33 seconds for Bisleri. The last call spanned a session interruption. The cause of the elapsed time is unconfirmed. These are whole-product timings and remain separate from the per-image analysis.
- GitHub main received d67ed9a for the quality gate and metrics, 54d2c30 for the evaluation view and browser checks, and eb06702 for OCR, timing probes and regressions.
