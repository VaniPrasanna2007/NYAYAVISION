# R1 field extraction and timing, 20 December 2026

**Latest local run** — [Phase 2 implementation results](PHASE2_IMPLEMENTATION_RESULTS.md).
The current [R1 evaluation](../backend/eval/r1_eval_report.json) scored 54/57 and averaged 38.8532 seconds per image.

## Historical baseline at 140a778

**BLOCKED** for Phase 2. [Historical result](https://github.com/VaniPrasanna2007/NYAYAVISION/blob/140a7781417f6106311c60d17b4bd2589d1ca54a/backend/eval/r1_eval_report.json) from the full-resolution pipeline `3df4b5dbacfb12d9`. The evaluator ran once with --fresh. All 37 original hashes matched the [manifest](../backend/eval/r1_dataset_manifest.json), with zero duplicates and zero OCR hits.

## Accuracy

**PASS** for the numerical threshold on available references only. 53/57 correct (92.98%), three incorrect and one missed. All 46 previously correct checks on 3279bc7 remain correct. Recovered the Parle-G company name, Bisleri, Ragi Cheela, Popcorn Kernels, Ceregrow and Marie Gold titles and the Sprite price. These are development-set results. They cannot establish independent accuracy on 50 genuine physical photographs.

Cross-side recovery is preliminary. The Sprite front quantity and price row corroborates INR 10 on the side where the rupee glyph was read as a leading 7. The original INR 710 candidate is preserved. A repeated word on multiple images supports the clipped company initial for Parle-G. Both normalized matches require manual verification. OCR confidence is separate. Do not use either candidate as an automatic compliance verdict.

**BLOCKED** for independent acceptance. The manifest has 37 hash-distinct project files. No independent signatures or complete per-photo field and language annotations were supplied. All 14 public sample-batch images were already included. Do not publish internal files or create inspection records to fill gaps. Files 18, 24, 27 and 36 have catalogue-style presentation and need original capture proof. Their checks remain in the denominator. Obtain at least the [13 required views](R1_CAPTURE_13.md) and independent review of all 50.

One check per nonempty annotated product field after multi-side consolidation. All 57 references count, including missed fields. No signed exclusions for inapplicability, unreadability or insufficient evidence. The 55 remaining product-field slots lack a disposition and cannot count as correct. The evaluator retains original matching, including exact phone digits, canonical price and quantity units, date components and full name token comparison. OCR confidence never contributes to this score. Per-image status and evidence line counts are in image_timings. Per-image correctness cannot be inferred from product-level references.

| Field | Correct | Wrong | Missed | Accuracy |
|---|---|---|---|---|
| manufacturer_name | 8/10 | 1 | 1 | 80.0% |
| product_name | 13/15 | 2 | 0 | 86.67% |
| consumer_care_phone | 8/8 | 0 | 0 | 100.0% |
| net_quantity | 11/11 | 0 | 0 | 100.0% |
| mfg_pack_date | 3/3 | 0 | 0 | 100.0% |
| mrp | 7/7 | 0 | 0 | 100.0% |
| unit_sale_price | 3/3 | 0 | 0 | 100.0% |

## Remaining errors

These are comparison failures, not findings against the manufacturers. The soap variant is incomplete. The millet back has an uncertain company role, and the front-only snack flavour is truncated. Do not fill it from another pack. The soap image prints a longer corporate name than the reference. No reference was edited.

| Product | Field | Reference | Prediction |
|---|---|---|---|
| R1-PROD-05-MYSORESANDAL | product_name | MYSORE SANDAL | MYSORE SOAP |
| R1-PROD-05-MYSORESANDAL | manufacturer_name | KARNATAKA SOAPS | KARNATAKA SOAPS & DETERGENTS LTD. |
| R1-PROD-15-DESINUTRI-KHICHDI | manufacturer_name | DESINUTRI FOODS PRIVATE LIMITED | missed |
| R1-PROD-16-LAYS-HOTCHIPS-FRONT | product_name | LAYS ASIAN FIERY CHILLI | LAYS HOT CHIPSYI ASIANFIERYCHE |

## Languages and quality

Controlled rendered Hindi and Telugu each passed 2/2 for MRP and net quantity. Original script is preserved in hindi_and_telugu_ocr_probes. English, Hindi and Telugu field accuracy on genuine language-labelled images remains **NOT VERIFIED** with zero independently language-tagged checks. The apparent regional hit on IMG-14 is Kannada on visual inspection. Obtain language-competent review on actual Hindi and Telugu packages. Gemini was disabled without a key.

Retake workflow **PASS** for tested cases. test_r1_gate covers sharp, soft, blurred, angled, rotated, clipped, glare, dark, corrupt and small images. The browser used actual preflight responses through local interception and tested replacement, retaining a readable back alongside a rejected front. The backend end-to-end test expects 422 with an image-specific retake before OCR on blocked images. Local clipping and glare tests are heuristic and cannot certify that every declaration is in frame.

## Uncached performance

**FAIL**. Windows CPU Intel Core i5-1235U. Local file read through serialized per-image declarations, excluding HTTP, MongoDB, cross-side consolidation and legal evaluation. All 37 reached OCR. Mean 17.7260 s, median 13.8470 s, P95 52.8343 s and maximum 56.7297 s. First image 13.8470 s. Remaining 36 mean 17.8337 s, median 13.9820 s and P95 52.8343 s. Only 5/37 finished below eight seconds. P95 uses nearest rank. The previous run averaged 16.5141 s with 8/37 below eight seconds. Latency regressed.

A and B share the processed pixel decode within one request. Empty contact crop retries are tracked against image hash, geometry and crop method. Original resolution and orientation probes remain intact. OCR averaged 16.9707 s including 9.1860 s refinement and 0.9929 s rotation. Regional retries averaged 0.7428 s where available, quality and preprocessing 0.6535 s, and declaration parsing 0.0761 s. Stages overlap. Images 21 and 28 each used over 25 s of refinement including the unenhanced party rescue. The slowest image 16 spent 7.564 s in refinement, so initial inference is also material. No speed claim can be made from eliminating duplicate work alone.

| Image | Side | Rotation ms | Script ms | Refinement ms | Total ms |
|---|---|---|---|---|---|
| R1-IMG-01 | front | 0.0 | 1132.4 | 909.5 | 13847.0 |
| R1-IMG-02 | back | 6814.8 | 0.0 | 5293.9 | 16136.0 |
| R1-IMG-03 | side | 0.0 | 315.8 | 5660.1 | 12329.0 |
| R1-IMG-04 | front | 0.0 | 0.0 | 19133.4 | 22962.0 |
| R1-IMG-05 | back | 0.0 | 0.0 | 13215.4 | 18205.1 |
| R1-IMG-06 | side | 0.0 | 0.0 | 7473.9 | 14118.2 |
| R1-IMG-07 | front | 0.0 | 0.0 | 3996.1 | 5996.2 |
| R1-IMG-08 | back | 0.0 | - | 22903.5 | 52834.3 |
| R1-IMG-09 | side | 0.0 | - | 4774.9 | 10494.2 |
| R1-IMG-10 | front | 0.0 | - | 8135.3 | 10164.9 |
| R1-IMG-11 | back | 0.0 | - | 18498.0 | 23020.7 |
| R1-IMG-12 | side | 0.0 | 1661.4 | 8991.6 | 21059.4 |
| R1-IMG-13 | front | 0.0 | 0.0 | 970.5 | 4840.8 |
| R1-IMG-14 | back | 0.0 | 514.4 | 10319.2 | 17442.2 |
| R1-IMG-15 | front | 0.0 | 0.0 | 13703.5 | 17091.0 |
| R1-IMG-16 | back | 26287.9 | 8519.1 | 7564.0 | 56729.7 |
| R1-IMG-17 | front | 0.0 | 0.0 | 2083.4 | 11794.8 |
| R1-IMG-18 | front | 0.0 | 0.0 | 5568.9 | 6866.2 |
| R1-IMG-19 | back | 0.0 | 442.8 | 4640.2 | 9463.0 |
| R1-IMG-20 | front | 0.0 | 681.3 | 10042.1 | 12932.1 |
| R1-IMG-21 | back | 0.0 | 4733.1 | 25724.8 | 47453.0 |
| R1-IMG-22 | front | 0.0 | 0.0 | 7674.0 | 9947.5 |
| R1-IMG-23 | back | 0.0 | 365.5 | 14611.7 | 30495.4 |
| R1-IMG-24 | front | 0.0 | 0.0 | 3187.3 | 4391.8 |
| R1-IMG-25 | back | 0.0 | 0.0 | 12548.4 | 17667.7 |
| R1-IMG-26 | side | 0.0 | 519.1 | 7288.9 | 24621.7 |
| R1-IMG-27 | front | 0.0 | 428.9 | 1388.7 | 4471.1 |
| R1-IMG-28 | back | 0.0 | 2947.9 | 26780.8 | 44681.5 |
| R1-IMG-29 | front | 0.0 | 0.0 | 13153.8 | 15392.5 |
| R1-IMG-30 | back | 0.0 | 0.0 | 7766.9 | 13845.8 |
| R1-IMG-31 | side | 0.0 | 1006.0 | 11736.4 | 22056.4 |
| R1-IMG-32 | front | 1330.2 | 0.0 | 3641.7 | 8029.5 |
| R1-IMG-33 | back | 1127.9 | 0.0 | 5691.4 | 9365.9 |
| R1-IMG-34 | side | 1176.3 | 0.0 | 5092.7 | 9399.3 |
| R1-IMG-35 | front | 0.0 | 0.0 | 7007.6 | 9511.5 |
| R1-IMG-36 | back | 0.0 | 1244.2 | 5452.5 | 15400.5 |
| R1-IMG-37 | front | 0.0 | 0.0 | 7257.2 | 10803.1 |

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
