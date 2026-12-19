# R1 original photograph intake

**BLOCKED** until 13 new originals are received and all 50 images have independent review. Use five actual packages. Keep all views for each row group on the same physical pack and batch. Do not copy screenshots, generate labels, resize an existing photo or count crops. Capture full label edges, perpendicular and glare-free, as original JPG, PNG or WEBP within 15 MB each.

| ID | Pack | View | Required visible evidence |
|---|---|---|---|
| R1-IMG-38 | A, Hindi/English edible oil | Front | Hindi name and volume |
| R1-IMG-39 | A | Back | Operator, address and contact block |
| R1-IMG-40 | A | Side | Printed MRP, lot, packing date and unit price if present |
| R1-IMG-41 | B, Hindi biscuits | Front | Devanagari name and net weight |
| R1-IMG-42 | B | Back | Hindi operator or care declaration and phone |
| R1-IMG-43 | B | Side | Date, price stamp and unit basis if printed |
| R1-IMG-44 | C, Telugu grain or dal | Front | Telugu name and quantity |
| R1-IMG-45 | C | Back | Telugu operator or care declaration and address |
| R1-IMG-46 | C | Side | Date, MRP and unit price if printed |
| R1-IMG-47 | D, snack pouch | Front | Brand, flavour and net weight |
| R1-IMG-48 | D | Back | Include crimp price, date and contact block |
| R1-IMG-49 | E, one litre water bottle | Front | Brand, generic name and volume |
| R1-IMG-50 | E | Back | Neck stamp, manufacturer and contact block |

Use the ID as filename. Provide product identity, side, photographer, date, source, permission for evaluation and publication and original SHA-256. Hold private originals outside Git. Check hashes and visually reject recrops or duplicate captures before intake.

Before viewing predictions, a language-competent reviewer should record each visible name, quantity, MRP, manufacturer or packer, packing or manufacturing date, consumer contact and unit price verbatim with image ID, location, script and side. Mark absent evidence, illegibility and inapplicability separately with reasons. Record reviewer, date and independent verification status. Keep script transcriptions separate from translations. Do not infer prices from totals or fill missing digits.

## Private intake commands

Run in backend with the project environment active. Print a blank JSON record using `python -m eval.validate_intake --template R1` or `python -m eval.validate_intake --template R2`. Save it in UTF-8 outside Git next to the authorized originals. Copy the case object per product and the image object per distinct view. Keep the signed document and permissions separately under the supplied reference IDs.

Use `python -m eval.validate_intake --file path/to/intake.json` before import. It verifies decoded uploads, unique hashes, file boundaries, metadata, dates, field coverage and separate reviewer IDs. It cannot authenticate signatures, permission grants or recrops. Confirm original capture and visual uniqueness manually. The R1 check also rejects hashes and IDs already in the reference manifest. No automatic database insertion or ground truth edits occur.

For each R1 photo complete all seven fields with VISIBLE and exact text or NOT_APPLICABLE, UNREADABLE or INSUFFICIENT_EVIDENCE with a reason. For mixed packs list each script and preserve the original text. On Hindi views 38-43 use language Hindi and script Devanagari for the relevant transcriptions. On Telugu views 44-46 use Telugu for both. Use English for English-only fields. After an independent comparison against the originals, link the signed field dispositions and source image IDs to the canonical product references before rerunning the full benchmark.

For R2 obtain at least 20 independent positive cases and additional controls. Freeze one target per adjudicated rule per label, with a boolean positive, expected issue code, image ID, printed text or documented absence, applicability and original pixel region [left, top, right, bottom]. Controls have an empty issue code. Current supported indication codes include MRP_TAX_WORDING, QUANTITY_QUALIFIER and ADDRESS_PIN. Preserve unsupported known violations in the denominator. A missing or wrong indication is a false negative. An alert on a confirmed negative is a false positive.

Run `python -m eval.validate_intake --file path/to/r2.json --evaluate` for private OCR, preliminary rule assessment and per-target TP/FP/FN/TN. Keep the output private with the corresponding input. It requires matching rule, issue, side-linked image and overlapping region. Use manual adjudication for boundary cases, including OCR-only omissions. The evaluator never grants legal approval.
