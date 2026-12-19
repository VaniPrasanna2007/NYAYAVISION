# R1 acceptance review, 20 December 2026

**BLOCKED**. Open R1 Evaluation at /r1. The [last full benchmark](../backend/eval/r1_eval_report.json) used fingerprint `4e89017504679c07` and zero OCR cache hits. It includes an experimental secondary-image resize that was removed after regressions. These numbers describe that experiment. The complete shipped pipeline is **NOT VERIFIED**. No second full run or substitution of targeted readings.

| Criterion | Measured | Status |
|---|---|---|
| Unique original files | 37 SHA-256 values, 16 product records, [13 still required](R1_CAPTURE_13.md) | BLOCKED |
| Independent review | 0 signed photos, 55 unspecified field slots | BLOCKED |
| Strict score | 40/57 (70.18%), 12 incorrect and 5 missed, target 85% | FAIL |
| Under 8 seconds | 4/37, average 21.5044 seconds | FAIL |
| Physical English, Hindi and Telugu accuracy | No independent language-specific references | NOT VERIFIED |
| Rendered Hindi and Telugu | 2/2 each on price and quantity | PASS |
| Gemini | Backend disabled and no configured key, no live request | BLOCKED |

One check per applicable annotated product field after multi-side consolidation. Wrong or missing values remain in the denominator. Matching, manifest and ground truth are unchanged. OCR confidence cannot earn credit. The cached script search found a Telugu-like fragment on IMG-14. Inspection of the original soap label shows Kannada, which cannot verify Telugu. Neither rendered probe proves physical label performance.

| Field | Correct | Incorrect | Missed | Accuracy |
|---|---|---|---|---|
| manufacturer_name | 6/10 | 2 | 2 | 60.0% |
| product_name | 8/15 | 7 | 0 | 53.33% |
| consumer_care_phone | 8/8 | 0 | 0 | 100.0% |
| net_quantity | 10/11 | 0 | 1 | 90.91% |
| mfg_pack_date | 1/3 | 1 | 1 | 33.33% |
| mrp | 5/7 | 2 | 0 | 71.43% |
| unit_sale_price | 2/3 | 0 | 1 | 66.67% |

## All 17 original mismatches

Product numbers follow the unchanged manifest. Six improved. The remaining eleven are still scored as failures, including where a shortened reference conflicts with the printed name.

| Product | Field | Observed cause or review need | Fresh result |
|---|---|---|---|
| R1-PROD-01-PARLEG | product_name | Separate logo missing from title despite successful isolated row replay | FAIL ORIGINAL GLUCO BISCUITS |
| R1-PROD-01-PARLEG | manufacturer_name | First letter lost from corporate line | FAIL ARLE PRODUCTS PVT.LTD. |
| R1-PROD-04-BISLERI | product_name | Vertical generic title separated from horizontal brand | PASS BISLERI PACKAGED DRINKING WATER |
| R1-PROD-05-MYSORESANDAL | product_name | Sandal variant lost, generic soap retained | FAIL MYSORE SOOP |
| R1-PROD-05-MYSORESANDAL | manufacturer_name | Printed Karnataka Soaps & Detergents Ltd. exceeds abbreviated reference | FAIL KARNATAKA SOAPS & DETERGENTS LTD. |
| R1-PROD-05-MYSORESANDAL | mrp | Currency glyph misread as 7 | PASS INR 42.00 |
| R1-PROD-06-RAGICHEELA | product_name | Extra brand-like token before title | FAIL ATURIK PROTEIN RICH RAGI CHEELA MIX |
| R1-PROD-08-ACTII | product_name | Logo merged into generic title | FAIL ACTI POPCORN KERNELS |
| R1-PROD-10-YIPPEE | mrp | Price in vertical column | PASS INR 75.00 |
| R1-PROD-11-CEREGROW | product_name | Generic cereal description appended | FAIL CEREGROW MULTIGRAIN CEREAL |
| R1-PROD-12-MARIEGOLD | product_name | Brand included with biscuit variant | FAIL BRITANNIA MARIE GOLD |
| R1-PROD-13-LAYS-HOTCHIPS | product_name | Overlapping flavour and promotional typography | PASS LAYS ASIAN FIERY CHILLI |
| R1-PROD-13-LAYS-HOTCHIPS | manufacturer_name | Web address competing with compact MfgMkt.by row | PASS PEPSICO INDIA HOLDINGS PVT LTD. |
| R1-PROD-14-SPRITE-250ML | mrp | Currency glyph read as leading digit without corroboration | FAIL INR 710.00 |
| R1-PROD-15-DESINUTRI-KHICHDI | product_name | Small ready-to-cook and nutrition badges appended | PASS DESI NUTRI MULTI MILLET KHICHDI |
| R1-PROD-15-DESINUTRI-KHICHDI | manufacturer_name | No reliable manufacturer row, marketer alone is insufficient | FAIL missed |
| R1-PROD-16-LAYS-HOTCHIPS-FRONT | product_name | Front-only fused variant and promotional lettering | FAIL LAYS SSTYIE' |

## Performance

Intel Core i5-1235U CPU, Windows. File read through per-image declaration serialization. Network, database and cross-side rules excluded. Cold 35.7365 s, 36 warm mean 21.1090 s, median 15.79385 s, nearest-rank P95 51.1042 s. Prior full mean 25.3266 s. Do not attribute this difference to the shipped build.

Mean OCR 20.4378 s, including refinement 11.4135 s and orientation search 1.4508 s. Preprocessing and quality averaged 0.7284 s. Script retries averaged 0.7151 s across the 30 native results. Seven fallback results lack native timing. Stages are nested. Long refinement includes contact polarity and full unenhanced operator retries on IMG-11, badge and headline retries on IMG-13 and operator retries on 21, 23 and 28. Retry lists show successful merges only.

| Image | Rotation ms | Script ms | Refinement ms | Total ms |
|---|---|---|---|---|
| R1-IMG-01 | 3619.3 | 1210.8 | 15519.7 | 35736.5 |
| R1-IMG-02 | 7906.1 | 0.0 | 5373.9 | 16498.4 |
| R1-IMG-03 | 0.0 | 353.5 | 5235.9 | 12350.8 |
| R1-IMG-04 | 0.0 | 0.0 | 19839.9 | 22954.7 |
| R1-IMG-05 | 0.0 | 0.0 | 13517.0 | 22491.3 |
| R1-IMG-06 | 0.0 | 0.0 | 7473.4 | 14446.0 |
| R1-IMG-07 | 0.0 | 0.0 | 2838.9 | 4357.7 |
| R1-IMG-08 | 0.0 | - | 14926.8 | 41050.0 |
| R1-IMG-09 | 0.0 | - | 5032.1 | 10949.6 |
| R1-IMG-10 | 0.0 | - | 8069.4 | 9880.4 |
| R1-IMG-11 | 0.0 | - | 41076.2 | 49873.6 |
| R1-IMG-12 | 0.0 | 1398.5 | 13658.1 | 38628.8 |
| R1-IMG-13 | 0.0 | 0.0 | 21012.6 | 25923.0 |
| R1-IMG-14 | 0.0 | 707.7 | 11011.9 | 19145.7 |
| R1-IMG-15 | 0.0 | 0.0 | 15076.3 | 18823.9 |
| R1-IMG-16 | 35427.5 | 8519.4 | 11081.2 | 68182.4 |
| R1-IMG-17 | 0.0 | 0.0 | 3202.7 | 14067.9 |
| R1-IMG-18 | 0.0 | 0.0 | 6391.8 | 7875.6 |
| R1-IMG-19 | 0.0 | 482.8 | 6761.9 | 12920.6 |
| R1-IMG-20 | 0.0 | 753.5 | 12028.3 | 15658.3 |
| R1-IMG-21 | 0.0 | - | 28676.7 | 51104.2 |
| R1-IMG-22 | 0.0 | - | 7712.7 | 9027.5 |
| R1-IMG-23 | 0.0 | - | 21279.6 | 28460.2 |
| R1-IMG-24 | 0.0 | 0.0 | 3731.1 | 23491.1 |
| R1-IMG-25 | 0.0 | 0.0 | 14989.5 | 21325.0 |
| R1-IMG-26 | 0.0 | 2026.2 | 9527.3 | 29314.3 |
| R1-IMG-27 | 0.0 | 416.6 | 1831.5 | 6228.5 |
| R1-IMG-28 | 0.0 | 3141.5 | 27876.9 | 46453.2 |
| R1-IMG-29 | 0.0 | 0.0 | 13002.4 | 15674.0 |
| R1-IMG-30 | 0.0 | 0.0 | 7959.9 | 14079.2 |
| R1-IMG-31 | 0.0 | 1146.0 | 13501.8 | 25309.9 |
| R1-IMG-32 | 2272.2 | 0.0 | 3661.6 | 9386.8 |
| R1-IMG-33 | 1457.1 | 0.0 | 4315.6 | 8303.7 |
| R1-IMG-34 | 1471.0 | 0.0 | 3483.9 | 7123.2 |
| R1-IMG-35 | 0.0 | 0.0 | 6407.7 | 8623.0 |
| R1-IMG-36 | 0.0 | 1295.7 | 5394.6 | 15913.7 |
| R1-IMG-37 | 1524.8 | 0.0 | 9818.7 | 14028.5 |

## Post-run regression checks

The experimental resize lost five previously correct Dabur readings (operator, quantity, MRP, unit price and manufacture date) and the Ragi Cheela date. Removed resizing and reused the original aligned crop for the second operator read. [Fresh targeted checks](../backend/eval/r1_full_resolution_checks.json) on fingerprint `1e3f3b969168fa51` recovered all six. Dabur 7/7, Ragi Cheela 5/6, Lay's 4/4, Desi Nutri 3/4. These four products overlap the benchmark. Never add their 19/21 to the 40/57 or substitute results. Neither 85% nor a full non-regression result is demonstrated.

R1 gate tests passed 22/22. The deployed changes preserve full resolution, avoid redundant crop decoding and repeated contact recovery after success, bypass automatic regional retries for numeric-only tokens and retain explicit language selection. The four-product timings do not establish a speed improvement across all photos.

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
