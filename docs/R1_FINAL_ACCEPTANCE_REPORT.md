# R1 field extraction and timing, 20 December 2026

**BLOCKED** for Phase 2. [Full result](../backend/eval/r1_eval_report.json) from the full-resolution pipeline `8e7915d7c012397d` in `e868c4d890e69f837b4846a598f172dd026f8537`. The evaluator ran once with --fresh. All 37 original hashes matched the [manifest](../backend/eval/r1_dataset_manifest.json), with zero duplicates and zero OCR hits. Open R1 Evaluation at /r1.

## Accuracy

**FAIL** on available references. 46/57 correct (80.70%), 10 wrong and one missed across 16 products. The previous 40/57 experiment and targeted recovery results remain historical. Seven checks improved and one regressed against 7811b3b. Bisleri's name again included the back descriptor instead of the brand. Its phone remained correct.

**BLOCKED** for independent acceptance. The manifest has 37 distinct project originals. No independent signatures or complete per-photo field and language annotations were supplied. All 14 public sample-batch images were already included. Do not publish internal files or create inspection records to fill gaps. Obtain the [13 required views](R1_CAPTURE_13.md) and independent review of all 50.

One check per nonempty annotated product field after multi-side consolidation. All 57 references count, including missed fields. No signed exclusions for inapplicability, unreadability or insufficient evidence. The 55 remaining product-field slots lack a disposition and cannot count as correct. The evaluator retains original matching, including exact phone digits, canonical price and quantity units, date components and full name token comparison. OCR confidence never contributes to this score. Per-image status and evidence line counts are in image_timings. Per-image correctness cannot be inferred from product-level references.

| Field | Correct | Wrong | Missed | Accuracy |
|---|---|---|---|---|
| manufacturer_name | 7/10 | 2 | 1 | 70.0% |
| product_name | 8/15 | 7 | 0 | 53.33% |
| consumer_care_phone | 8/8 | 0 | 0 | 100.0% |
| net_quantity | 11/11 | 0 | 0 | 100.0% |
| mfg_pack_date | 3/3 | 0 | 0 | 100.0% |
| mrp | 6/7 | 1 | 0 | 85.71% |
| unit_sale_price | 3/3 | 0 | 0 | 100.0% |

## Remaining errors

These are comparison failures, not findings against the manufacturers. Check missing company initials, incomplete variant lettering, marketing text and the currency glyph. The soap image prints a longer corporate name than the reference. No reference was edited.

| Product | Field | Reference | Prediction |
|---|---|---|---|
| R1-PROD-01-PARLEG | manufacturer_name | PARLE PRODUCTS PVT LTD | ARLE PRODUCTS PVT.LTD. |
| R1-PROD-04-BISLERI | product_name | BISLERI PACKAGED DRINKING WATER | PACKAGED DRINKING WATER OZONISED |
| R1-PROD-05-MYSORESANDAL | product_name | MYSORE SANDAL | MYSORE SOAP |
| R1-PROD-05-MYSORESANDAL | manufacturer_name | KARNATAKA SOAPS | KARNATAKA SOAPS & DETERGENTS LTD. |
| R1-PROD-06-RAGICHEELA | product_name | PROTEIN RICH RAGI CHEELA MIX | ATURIK PROTEIN RICH RAGI CHEELA MIX |
| R1-PROD-08-ACTII | product_name | POPCORN KERNELS | ACTI POPCORN KERNELS |
| R1-PROD-11-CEREGROW | product_name | CEREGROW | CEREGROW MULTIGRAIN CEREAL |
| R1-PROD-12-MARIEGOLD | product_name | MARIE GOLD | BRITANNIA MARIE GOLD |
| R1-PROD-14-SPRITE-250ML | mrp | INR 10.00 | INR 710.00 |
| R1-PROD-15-DESINUTRI-KHICHDI | manufacturer_name | DESINUTRI FOODS PRIVATE LIMITED | missed |
| R1-PROD-16-LAYS-HOTCHIPS-FRONT | product_name | LAYS ASIAN FIERY CHILLI | LAYS HOT CHIPSYI ASIANFIERYCHE |

## Languages and quality

Controlled rendered Hindi and Telugu each passed 2/2 for MRP and net quantity. Original script is preserved in hindi_and_telugu_ocr_probes. English, Hindi and Telugu field accuracy on genuine language-labelled images remains **NOT VERIFIED** with zero independently language-tagged checks. The apparent regional hit on IMG-14 is Kannada on visual inspection. Obtain language-competent review on actual Hindi and Telugu packages. Gemini was disabled without a key.

Retake workflow **PASS** for tested cases. test_r1_gate covers sharp, soft, blurred, angled, rotated, clipped, glare, dark, corrupt and small images. The browser used actual preflight responses through local interception and tested replacement, retaining a readable back alongside a rejected front. The backend end-to-end test expects 422 with an image-specific retake before OCR on blocked images. Local clipping and glare tests are heuristic and cannot certify that every declaration is in frame.

## Uncached performance

**FAIL**. Windows CPU Intel Core i5-1235U. Local file read through serialized per-image declarations, excluding HTTP, MongoDB, cross-side consolidation and legal evaluation. All 37 reached OCR. Mean 16.5141 s, median 13.0682 s, P95 50.5761 s and maximum 52.3780 s. First image 17.3716 s. Remaining 36 mean 16.4903 s, median 12.6957 s and P95 50.5761 s. Only 8/37 finished below eight seconds. P95 uses nearest rank.

Orientation probes now run in two bounded workers with deterministic scoring order. No recovery stage was removed or input reduced. Average OCR wall time was 15.7152 s including 8.3258 s refinement and 0.9656 s rotation. Native script retries averaged 0.7024 s where recorded. Quality and preprocessing averaged 0.5929 s and declaration parsing 0.1820 s. Stages overlap. Missing script times denote fallback. Earlier 21.5044 s mean involved different processing and cannot isolate the effect of concurrency.

| Image | Side | Rotation ms | Script ms | Refinement ms | Total ms |
|---|---|---|---|---|---|
| R1-IMG-01 | front | 0.0 | 1211.5 | 1241.4 | 17371.6 |
| R1-IMG-02 | back | 7834.5 | 0.0 | 6015.0 | 18186.5 |
| R1-IMG-03 | side | 0.0 | 316.1 | 5702.1 | 13068.2 |
| R1-IMG-04 | front | 0.0 | 0.0 | 19666.6 | 23514.5 |
| R1-IMG-05 | back | 0.0 | 0.0 | 14139.2 | 22760.7 |
| R1-IMG-06 | side | 0.0 | 0.0 | 6708.0 | 13718.0 |
| R1-IMG-07 | front | 0.0 | 0.0 | 2877.0 | 4449.4 |
| R1-IMG-08 | back | 0.0 | - | 22641.3 | 50576.1 |
| R1-IMG-09 | side | 0.0 | - | 4956.3 | 11298.7 |
| R1-IMG-10 | front | 0.0 | - | 8514.4 | 10588.9 |
| R1-IMG-11 | back | 0.0 | - | 14756.0 | 19179.4 |
| R1-IMG-12 | side | 0.0 | 1441.2 | 7005.4 | 18182.5 |
| R1-IMG-13 | front | 0.0 | 0.0 | 584.1 | 4313.0 |
| R1-IMG-14 | back | 0.0 | 683.3 | 10533.4 | 18110.1 |
| R1-IMG-15 | front | 0.0 | 0.0 | 11016.0 | 13771.0 |
| R1-IMG-16 | back | 24336.7 | 8438.7 | 7721.6 | 52378.0 |
| R1-IMG-17 | front | 0.0 | 0.0 | 2546.1 | 12323.2 |
| R1-IMG-18 | front | 0.0 | 0.0 | 5264.9 | 7141.0 |
| R1-IMG-19 | back | 0.0 | 370.4 | 4341.4 | 9002.2 |
| R1-IMG-20 | front | 0.0 | 678.1 | 8818.2 | 11567.7 |
| R1-IMG-21 | back | 0.0 | 4688.9 | 23625.9 | 44291.6 |
| R1-IMG-22 | front | 0.0 | 0.0 | 7676.3 | 9945.9 |
| R1-IMG-23 | back | 0.0 | 368.8 | 16005.9 | 31786.2 |
| R1-IMG-24 | front | 0.0 | 0.0 | 3522.1 | 4913.7 |
| R1-IMG-25 | back | 0.0 | 0.0 | 12343.4 | 18068.1 |
| R1-IMG-26 | side | 0.0 | 451.6 | 5737.4 | 22611.4 |
| R1-IMG-27 | front | 0.0 | 293.4 | 1175.1 | 3628.0 |
| R1-IMG-28 | back | 0.0 | 2305.1 | 19158.2 | 32561.6 |
| R1-IMG-29 | front | 0.0 | 0.0 | 8211.6 | 9746.3 |
| R1-IMG-30 | back | 0.0 | 0.0 | 6029.0 | 10393.1 |
| R1-IMG-31 | side | 0.0 | 912.3 | 10450.2 | 20049.2 |
| R1-IMG-32 | front | 1343.1 | 0.0 | 3459.6 | 7013.1 |
| R1-IMG-33 | back | 986.8 | 0.0 | 5516.0 | 8572.2 |
| R1-IMG-34 | side | 1227.7 | 0.0 | 3606.6 | 6912.0 |
| R1-IMG-35 | front | 0.0 | 0.0 | 4624.1 | 6567.0 |
| R1-IMG-36 | back | 0.0 | 1019.2 | 4867.4 | 13072.2 |
| R1-IMG-37 | front | 0.0 | 0.0 | 6996.3 | 9389.2 |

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
