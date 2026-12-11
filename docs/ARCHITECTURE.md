# NYAYA VISION — Production Application Architecture & Folder Structure Proposal

**Project:** NYAYA VISION (SIH26034 — Team NYAYA TECH)  
**Domain:** Legal Metrology (Packaged Commodities) Rules, 2011 Compliance Verification  
**Reference:** Department of Consumer Affairs — Legal Metrology Act, 2009 & LM (PC) Rules, 2011  
**Status:** Architecture & Folder Structure Proposal (Awaiting Approval Before Implementation)

---

## 1. System Principles & Constraints

1. **100% Local & Open-Source Execution:** Runs entirely on localhost using local MongoDB Community Edition (`v8.2.3`), local OpenCV, local OCR (Tesseract OCR / PaddleOCR), and local PDF/DOCX generation — zero paid APIs, zero cloud dependencies.
2. **No Fake AI / No Hardcoded Compliance / No Mock Analytics:**
   - Every declaration, bounding box, font measurement, and confidence score is computed from actual OCR + deterministic layout/regex/fuzzy extraction.
   - Every compliance verdict (`PASS`, `FAIL`, `WARNING`, `NOT_APPLICABLE`, `MANUAL_VERIFY`) is evaluated by the rule engine against database-stored Legal Metrology rules.
   - Every dashboard KPI and Recharts chart is aggregated directly from MongoDB `inspections` and `products` collections.
3. **Environment Alignment (Verified on Host):**
   - **OS:** Windows (`Node v22.14.0`, `Python 3.13.5`, `MongoDB Server v8.2.3` running locally).
   - **OCR Strategy:** Primary local **Tesseract OCR** (`pytesseract` + `UB-Mannheim.TesseractOCR` installed via `winget`, supporting `eng` + optional `hin` Devanagari) behind a modular `OCREngine` abstraction, with optional **PaddleOCR** (`paddleocr`) provider support when compatible wheels are present. Using an adapter interface decouples OCR engine selection from downstream extraction and font analysis.
   - **Visual Identity:** Navy (`#0F1E36`, `#1B365D`), Crisp White (`#FFFFFF`, `#F8FAFC`), and Legal Gold (`#C89B3C`, `#E5B84B`) — authoritative civic/regulatory aesthetic.

---

## 2. High-Level Modular Architecture

```text
┌────────────────────────────────────────────────────────────────────────────┐
│                   FRONTEND (React.js + Vite + Tailwind + Recharts)         │
│  Navy / White / Gold UI • Role-Guarded Routes • Canvas Evidence Viewer     │
└─────────────────────────────────────┬──────────────────────────────────────┘
                                      │ HTTPS/HTTP REST (JSON, Multipart, Blob)
                                      ▼
┌────────────────────────────────────────────────────────────────────────────┐
│                        BACKEND API (Python 3.13 + FastAPI)                 │
│  Pydantic v2 Validation • JWT Auth & RBAC • Global Exception Handlers      │
├──────────────────┬──────────────────┬──────────────────┬───────────────────┤
│ Core Domain      │ Vision & OCR     │ Compliance &     │ Reporting &       │
│ Modules          │ Pipeline         │ Legal Engine     │ Repository        │
├──────────────────┼──────────────────┼──────────────────┼───────────────────┤
│ • Auth & Users   │ • Image Preproc  │ • Declaration    │ • Evidence        │
│ • Inspection     │   (OpenCV)       │   Identifier     │   Annotator       │
│   Management     │ • OCR Extractor  │ • Legal Rule     │ • Report Builder  │
│ • Product Repo   │   (Tesseract /   │   Engine (2011)  │   (PDF + DOCX)    │
│ • Analytics      │   PaddleOCR)     │ • Font & Read-   │ • Admin & Rule    │
│   Aggregator     │ • Barcode/QR     │   ability Engine │   Management      │
└────────┬─────────┴────────┬─────────┴────────┬─────────┴─────────┬─────────┘
         │                  │                  │                   │
         ▼                  ▼                  ▼                   ▼
┌─────────────────────────────────┐  ┌───────────────────────────────────────┐
│   MongoDB Community Edition     │  │      Local File Storage (./storage)   │
│   (nyaya_vision database)       │  │  originals / preprocessed / annotated │
│   users, products, inspections, │  │  evidence_crops / reports (PDF/DOCX)  │
│   legal_rules, audit_logs       │  └───────────────────────────────────────┘
└─────────────────────────────────┘
```

---

## 3. UI Design System (Navy, White & Gold)

| Token | Hex | Usage |
|---|---|---|
| `navy-950` | `#0A1628` | Sidebar background, primary headers, PDF cover banners |
| `navy-900` | `#0F1E36` | Primary text, navigation active bar, data table headers |
| `navy-700` | `#1E3A5F` | Secondary buttons, section titles, chart primary series |
| `gold-500` | `#C89B3C` | Primary CTA highlights, active borders, emblem/badge accents |
| `gold-400` | `#D9B35C` | Hover accents, warning-level highlights, KPI accent strips |
| `surface-white` | `#FFFFFF` | Cards, panels, modals, form containers |
| `surface-slate` | `#F4F6F9` | Page canvas background |
| `status-pass` | `#15803D` | `PASS` / `COMPLIANT` badges & bounding boxes |
| `status-fail` | `#B91C1C` | `FAIL` / `NON_COMPLIANT` badges & violation boxes |
| `status-warn` | `#B45309` | `WARNING` / `CALIBRATION_REQUIRED` / `MANUAL_VERIFY` |

---

## 4. Module Breakdown & Service Responsibilities

### 4.1 Authentication Module (`auth`)
- **Responsibilities:** User registration (admin-controlled or seeded), Argon2 password hashing, JWT access/refresh token issuance (`HS256`), role-based access dependencies (`inspector`, `reviewer`, `admin`), token validation, and login audit logging.
- **No shortcuts:** All protected endpoints verify JWT signature, expiration, active status, and role permissions.

### 4.2 Dashboard Module (`analytics`)
- **Responsibilities:** Real-time MongoDB aggregation pipelines computing KPIs, compliance status distribution, violation counts by Legal Metrology rule code, compliance score trends over time, category risk breakdown, and recent inspections.
- **Data source:** 100% computed from `inspections` and `products` collections.

### 4.3 Product Scanning Module (`scanning`)
- **Responsibilities:** Accepts multi-panel image uploads (`front_pdp`, `back_panel`, `side_panel`, `top_bottom`), product metadata (or links to an existing Product Repository SKU), and optional physical calibration parameters (`pdp_width_cm`, `pdp_height_cm`, `dpi`). Orchestrates the end-to-end synchronous/background inspection pipeline and persists full intermediate & final artifacts.

### 4.4 Image Preprocessing Module (`preprocessing_service`)
- **Responsibilities (OpenCV + Pillow):**
  1. EXIF orientation normalization (`ImageOps.exif_transpose`).
  2. Quality telemetry: Laplacian variance (`blur_score`), HSV highlight saturation (`glare_ratio`), mean luminance (`brightness`), resolution check.
  3. Geometric deskewing using Hough/minAreaRect angle estimation on foreground text edges.
  4. Denoising (`fastNlMeansDenoisingColored` / bilateral filter) + LAB-space CLAHE contrast enhancement for glossy/metallic pouches.
  5. Outputs preprocessed images for OCR while preserving unmodified originals for color/contrast measurement and legal chain-of-custody (`SHA-256`).

### 4.5 OCR Extraction Module (`ocr_service`)
- **Responsibilities:**
  1. Abstract `BaseOCREngine` interface with `TesseractOCRProvider` (`pytesseract.image_to_data` at word/line level with OEM 3, PSM 6/11 + rotation fallback `0°/90°/180°/270°` if mean confidence is poor) and optional `PaddleOCRProvider`.
  2. Outputs normalized `OCRBlock` records (`block_id`, `image_id`, `text`, `confidence`, `bbox [x1, y1, x2, y2]`, `polygon`, `line_id`, `block_num`).
  3. Line & spatial paragraph clustering to preserve multi-line addresses and grouped price blocks.
  4. Barcode/QR decoding (`pyzbar` / `zxing-cpp` / OpenCV QRCodeDetector) when present on labels.

### 4.6 Declaration Identification Module (`declaration_service`)
- **Responsibilities:** Maps clustered OCR blocks to mandatory Legal Metrology declarations using anchor keyword matching (`rapidfuzz` partial/token matching to tolerate minor OCR noise), contextual windowing, and domain-specific regex/unit parsers:
  - `generic_name` (Common/Generic name of commodity)
  - `manufacturer_packer_importer` (Entity type, name, full address, 6-digit Indian PIN code)
  - `country_of_origin` (Mandatory for imported goods)
  - `net_quantity` (Numeric value, unit, standardized SI unit check, prohibition of `"approx."` / `"when packed"`)
  - `mrp` (Currency symbol `₹/Rs./INR`, numeric amount, presence of `"Inclusive of all taxes"` / `"Incl. of all taxes"`)
  - `unit_sale_price` (Where applicable per 2022/2024 amendments)
  - `mfg_pack_import_date` (Month & Year of manufacture/packing/import — distinct from expiry)
  - `expiry_best_before` (Best Before / Use By / Expiry when applicable)
  - `consumer_care` (Contact person/designation, address, toll-free/phone, email)
- Each extracted field retains `raw_text`, `normalized_value`, `confidence`, `source_image_id`, `source_block_ids`, `bbox`, and `edited_by_user` flag.

### 4.7 Legal Rule Engine (`rule_engine_service`)
- **Responsibilities:** Deterministic evaluator loading active rule definitions from MongoDB `legal_rules` (seeded from Legal Metrology (Packaged Commodities) Rules, 2011).
- Evaluates applicability (`is_imported`, `is_food`, `is_ecommerce`, `is_small_pack_under_10g_ml`, `is_wholesale`) before firing rules so exemptions (e.g., Rule 26 small-pack exemptions) never produce false failures.
- Produces per-rule `RuleEvaluationResult` (`PASS`, `FAIL`, `WARNING`, `NOT_APPLICABLE`, `MANUAL_VERIFY`), statutory citation, severity (`critical`, `major`, `minor`), explanation, evidence `bbox` references, and remediation steps.
- Computes weighted `compliance_score` (0–100) and `overall_status` (`COMPLIANT`, `NON_COMPLIANT`, `NEEDS_REVIEW`).

### 4.8 Font & Readability Analysis Module (`font_readability_service`)
- **Responsibilities:**
  1. Measures character/line pixel height from OCR bounding boxes per declaration.
  2. **Calibrated physical height (mm):** When `pdp_width_cm` & `pdp_height_cm` or `dpi` are provided, computes `pdp_area_cm2` and converts pixel heights to `mm`, verifying against **Rule 7** brackets (`≤50 cm² → 1 mm`, `50–100 cm² → 2 mm`, `100–500 cm² → 4 mm`, `500–2500 cm² → 6 mm`, `>2500 cm² → 10 mm`, plus molded/blown container rules).
  3. **Uncalibrated mode:** Explicitly reports `pixel_height`, `pdp_height_ratio`, and flags Rule 7 physical check as `WARNING` (`calibration_required: true`) — never fabricates mm values.
  4. **Contrast & Legibility (Rule 9):** Segments foreground text vs. surrounding local background inside each declaration `bbox` using Otsu thresholding on the original image, computing **WCAG relative luminance contrast ratio** (flagging `< 3.0:1`).

### 4.9 Evidence Annotation Module (`evidence_service`)
- **Responsibilities:**
  1. Renders server-side annotated panel PNGs with color-coded bounding boxes (`green=PASS`, `red=FAIL`, `amber=WARNING`, `navy=OCR/Barcode`) and rule tags (`R6(1)(e)`, `R7`, etc.).
  2. Generates zoomed/padded **evidence crop thumbnails** around each key declaration and violation for embedding inside PDF and DOCX reports.

### 4.10 Compliance Reporting Module (`report_service`)
- **Responsibilities:**
  1. Manages editable report state (`inspector_notes`, `recommended_action`, manual finding overrides with mandatory reason & immutable `original_status` preservation).
  2. **PDF Generation (`ReportLab`):** Formal multi-page compliance dossier featuring Navy/Gold header, case metadata, SHA-256 chain-of-custody hashes, Compliance Score summary, annotated label image, cropped evidence table, full Rule-by-Rule Audit Table, Font/Contrast telemetry, override audit trail, and inspector sign-off block.
  3. **Editable DOCX Generation (`python-docx`):** Structured, fully editable Microsoft Word `.docx` document mirroring all sections, embedded annotated images, evidence crops, and native Word tables so legal officers can annotate or issue formal notices.

### 4.11 Product Repository Module (`product_service`)
- **Responsibilities:** Catalogs inspected SKUs / products (`brand`, `generic_name`, `category`, `gtin_barcode`, `manufacturer`, `default_pdp_dimensions`, `inspection_count`, `latest_compliance_status`, `compliance_history_ids`). Allows inspectors to link repeat scans of the same product to track remediation over time.

### 4.12 Inspection Management Module (`inspection_service`)
- **Responsibilities:** CRUD, lifecycle state (`PROCESSING`, `COMPLETED`, `FAILED`, `FINALIZED`), multi-field search & filtering, re-evaluation after manual declaration correction or PDP calibration update, and cascade cleanup on deletion.

### 4.13 Admin & Rule Management Module (`admin_service`)
- **Responsibilities:** User lifecycle management (create, activate/deactivate, role assignment), Legal Metrology rule catalog CRUD/threshold tuning (`is_active`, `severity`, `parameters`), and immutable `audit_logs` querying.

---

## 5. Frontend Routes

| Route | Access | Module / Page | Purpose |
|---|---|---|---|
| `/login` | Public | `LoginPage` | Email/password sign-in, JWT acquisition |
| `/` | Authenticated | `DashboardPage` | Live KPIs, Recharts violation/trend charts, recent inspections |
| `/scan` | `inspector`, `reviewer`, `admin` | `ProductScanPage` | Multi-panel image upload, SKU link, product flags, PDP calibration |
| `/inspections` | Authenticated | `InspectionsListPage` | Searchable, filterable inspection ledger & status badges |
| `/inspections/:id` | Authenticated | `InspectionDetailPage` | Split-pane Interactive Evidence Canvas + Declarations + Rules + Font + Report Editor/Export |
| `/products` | Authenticated | `ProductsRepositoryPage` | Product SKU catalog, repeat-scan compliance timeline |
| `/products/:id` | Authenticated | `ProductDetailPage` | SKU metadata, historical inspections, remediation trend |
| `/rules` | Authenticated | `RulesLibraryPage` | Searchable Legal Metrology (PC) Rules 2011 reference |
| `/admin/rules` | `admin` | `AdminRulesPage` | Enable/disable rules, edit parameters/severity |
| `/admin/users` | `admin` | `AdminUsersPage` | User creation, role assignment, status toggle |
| `/admin/audit-logs` | `admin` | `AdminAuditLogsPage` | Security & compliance override audit trail |
| `*` | Authenticated | `NotFoundPage` | Clean 404 redirect |

---

## 6. Backend API Endpoints (`/api/v1`)

### 6.1 Auth (`/api/v1/auth`)
- `POST /auth/login` — Authenticate user, return `TokenResponse` (access token + user profile).
- `POST /auth/refresh` — Refresh access token using refresh token.
- `GET /auth/me` — Get current authenticated user profile.
- `POST /auth/change-password` — Update own password.

### 6.2 Dashboard & Analytics (`/api/v1/analytics`)
- `GET /analytics/overview` — KPI counts, pass/fail rates, average compliance score, active rules count.
- `GET /analytics/violations-by-rule` — Top violated Legal Metrology rules (for Recharts BarChart).
- `GET /analytics/trends?days=30` — Time-series compliance & scan volume (for Recharts Area/LineChart).
- `GET /analytics/categories` — Compliance breakdown by product category (for Recharts Pie/BarChart).

### 6.3 Scanning & Inspections (`/api/v1/inspections`)
- `POST /inspections` — Multipart upload (`images[]`, `panel_types[]`, JSON metadata + optional calibration + optional `product_id`). Runs preprocessing → OCR → extraction → font analysis → rule engine → evidence annotation; returns `InspectionDetailResponse`.
- `GET /inspections` — Paginated list (`page`, `limit`, `status`, `category`, `search`, `date_from`, `date_to`, `inspector_id`).
- `GET /inspections/{id}` — Full inspection document (`declarations`, `rule_results`, `font_analysis`, `images`, `ocr_blocks`, `report`).
- `PATCH /inspections/{id}/calibration` — Update PDP physical dimensions / DPI and re-run Font + Rule Engine.
- `PATCH /inspections/{id}/declarations` — Correct extracted declaration fields manually and re-run Rule Engine.
- `POST /inspections/{id}/re-evaluate` — Re-run compliance engine using current rules & declarations.
- `DELETE /inspections/{id}` — (`admin` only) Delete inspection & local files.
- `GET /inspections/{id}/images/{image_id}/{variant}` — Serve `original | preprocessed | annotated | crop/{field}` securely with auth check.

### 6.4 Compliance Reporting (`/api/v1/reports`)
- `PATCH /inspections/{id}/report` — Update `inspector_notes`, `recommended_action`, or override individual `rule_results` (`reviewer`/`admin` for overrides).
- `POST /inspections/{id}/report/finalize` — (`reviewer`/`admin`) Lock & timestamp finalized compliance verdict.
- `GET /inspections/{id}/report/pdf` — Stream locally generated PDF report (`application/pdf`).
- `GET /inspections/{id}/report/docx` — Stream locally generated editable DOCX report (`application/vnd.openxmlformats-officedocument.wordprocessingml.document`).
- `GET /inspections/{id}/report/json` — Download machine-readable JSON dossier.

### 6.5 Product Repository (`/api/v1/products`)
- `POST /products` — Create product SKU record.
- `GET /products` — Search/paginate product repository.
- `GET /products/{id}` — Get SKU details + linked inspections timeline.
- `PATCH /products/{id}` — Update SKU metadata or default PDP dimensions.
- `DELETE /products/{id}` — (`admin`) Remove unlinked or archived SKU.

### 6.6 Legal Rules & Admin (`/api/v1/rules`, `/api/v1/admin`)
- `GET /rules` — List/filter Legal Metrology rules.
- `GET /rules/{rule_code}` — Rule details & statutory text.
- `POST /admin/rules` — (`admin`) Add custom/amended rule definition.
- `PATCH /admin/rules/{rule_code}` — (`admin`) Update severity, active flag, thresholds.
- `GET /admin/users` / `POST /admin/users` / `PATCH /admin/users/{id}` — (`admin`) User & role management.
- `GET /admin/audit-logs` — (`admin`) Paginated system & override audit trail.

### 6.7 System Health
- `GET /health` — Verifies MongoDB connectivity, Tesseract/OCR engine availability, and storage directory writability.

---

## 7. Database Collections & Schemas (MongoDB `nyaya_vision`)

### 7.1 `users`
- Indexes: `email` (unique), `role`
- Fields: `_id`, `email`, `full_name`, `password_hash`, `role` (`inspector` | `reviewer` | `admin`), `department`, `is_active`, `created_at`, `last_login_at`.

### 7.2 `products`
- Indexes: `sku_code` (unique sparse), `barcode_gtin`, `brand`, `category`
- Fields: `_id`, `sku_code`, `product_name`, `generic_name`, `brand`, `manufacturer_name`, `category`, `barcode_gtin`, `default_pdp_width_cm`, `default_pdp_height_cm`, `is_imported`, `is_food`, `latest_inspection_id`, `latest_status`, `latest_score`, `inspection_count`, `created_by`, `created_at`, `updated_at`.

### 7.3 `legal_rules`
- Indexes: `rule_code` (unique), `rule_group`, `is_active`
- Fields: `_id`, `rule_code` (e.g. `LM-R6-1A`), `rule_group` (`Rule 4`, `Rule 6`, `Rule 7`, `Rule 8`, `Rule 9`, `Rule 18`, `Rule 26`), `act_citation`, `title`, `description`, `severity` (`critical` | `major` | `minor`), `check_type`, `applicability` (`categories[]`, `requires_imported`, `exempt_small_pack`), `parameters` (`dict`), `remediation`, `is_active`, `version`, `updated_at`.

### 7.4 `inspections`
- Indexes: `inspection_code` (unique), `created_at`, `product_id`, `created_by`, `compliance_summary.overall_status`, `product_context.category`
- Fields:
  - `_id`, `inspection_code` (`NYV-YYYY-NNNN`), `status` (`PROCESSING` | `COMPLETED` | `FAILED` | `FINALIZED`), `product_id` (nullable ObjectId ref)
  - `product_context`: `{ product_name, brand, category, is_imported, is_food, is_ecommerce, is_small_pack, is_wholesale }`
  - `calibration`: `{ mode ("none" | "pdp_dimensions" | "dpi"), pdp_width_cm, pdp_height_cm, pdp_area_cm2, dpi, pixels_per_mm }`
  - `images[]`: `{ image_id, panel_type, filename, mime_type, sha256, width_px, height_px, paths: { original, preprocessed, annotated }, quality: { blur_score, glare_ratio, brightness, skew_angle, resolution_ok, warnings[] } }`
  - `ocr_blocks[]`: `{ block_id, image_id, text, confidence, bbox, polygon, line_id, engine }`
  - `barcodes[]`: `{ image_id, format, value, bbox }`
  - `declarations`: map of declaration key → `{ key, label, present, raw_text, normalized_value, confidence, source_image_id, source_block_ids[], bbox, manually_edited, edited_by, edited_at }`
  - `font_analysis`: `{ calibrated, pdp_area_cm2, required_min_height_mm, measurements: [{ field_key, pixel_height, estimated_mm, required_mm, height_ratio_to_pdp, contrast_ratio, contrast_ok, font_status }], overall_readability_status }`
  - `rule_results[]`: `{ rule_code, title, act_citation, severity, automated_status, effective_status, message, evidence_image_id, evidence_bboxes[], evidence_crop_path, remediation, override: { is_overridden, status, reason, overridden_by, overridden_at } }`
  - `compliance_summary`: `{ overall_status, compliance_score, total_rules_evaluated, passed_count, failed_count, warning_count, not_applicable_count, critical_failures }`
  - `report`: `{ inspector_notes, recommended_action, finalized, finalized_by, finalized_at, generated_pdf_path, generated_docx_path, revision_history[] }`
  - `processing_meta`: `{ ocr_engine, pipeline_duration_ms, error_message }`
  - `created_by`, `created_at`, `updated_at`

### 7.5 `audit_logs`
- Indexes: `timestamp`, `actor_id`, `resource_type`
- Fields: `_id`, `actor_id`, `actor_email`, `actor_role`, `action`, `resource_type`, `resource_id`, `details`, `timestamp`.

---

## 8. Core Pydantic Request & Response Schemas

- **Auth:** `LoginRequest`, `TokenResponse(access_token, refresh_token, token_type, user)`, `UserCreate`, `UserUpdate`, `UserPublic`.
- **Product:** `ProductCreate`, `ProductUpdate`, `ProductResponse`, `ProductListResponse`.
- **Inspection:**
  - `ProductContextInput` (`product_name`, `category`, `is_imported`, `is_food`, `is_ecommerce`, `is_small_pack`, `is_wholesale`)
  - `CalibrationInput` (`mode`, `pdp_width_cm`, `pdp_height_cm`, `dpi`)
  - `InspectionCreateMetadata` (validated from multipart `metadata_json` form field)
  - `DeclarationUpdateRequest` (`declarations: Dict[str, str]`, `reason: str`)
  - `InspectionSummaryResponse`, `InspectionDetailResponse`, `InspectionListResponse`.
- **Reporting:**
  - `RuleOverrideItem` (`rule_code`, `new_status`, `reason`)
  - `ReportUpdateRequest` (`inspector_notes`, `recommended_action`, `overrides: List[RuleOverrideItem]`)
  - `ReportFinalizeRequest` (`final_remarks`).
- **Rules & Analytics:** `LegalRuleCreate`, `LegalRuleUpdate`, `LegalRuleResponse`, `AnalyticsOverviewResponse`, `RuleViolationStat`, `TrendPoint`.

---

## 9. End-to-End Data Flow (Scanning Pipeline)

```text
1. Client uploads 1..6 panel images + ProductContextInput + CalibrationInput
   │
2. FastAPI validates MIME/magic-bytes, size (<=15MB), computes SHA-256, saves originals
   │
3. ImagePreprocessingService (OpenCV):
   ├── EXIF transpose -> Blur/Glare/Brightness telemetry -> Deskew -> Denoise + CLAHE
   └── Saves _preprocessed.png
   │
4. OCRExtractionService (Tesseract / PaddleOCR + Barcode):
   ├── Extracts word/line polygons, text, confidence (auto-rotates if initial conf < threshold)
   ├── Clusters lines into logical blocks
   └── Decodes EAN/QR barcodes
   │
5. DeclarationIdentificationService:
   ├── Fuzzy anchor matching + multi-line spatial capture + regex/unit normalization
   └── Maps 9+ statutory declarations to source image_id & bounding boxes
   │
6. FontReadabilityService:
   ├── Computes bbox pixel height & calibrated mm height (if calibration provided)
   ├── Maps PDP area (cm²) to Rule 7 bracket threshold
   └── Computes WCAG foreground/background contrast ratio on original image
   │
7. LegalRuleEngine:
   ├── Loads active rules from MongoDB `legal_rules`
   ├── Filters by applicability (domestic/imported, food/non-food, small pack, e-commerce)
   └── Evaluates PASS / FAIL / WARNING / NOT_APPLICABLE + weighted compliance_score
   │
8. EvidenceAnnotationService:
   ├── Renders _annotated.png with color-coded bounding boxes & rule labels
   └── Generates cropped declaration/violation PNG snippets
   │
9. MongoDB Persistence & Product Repo Update:
   ├── Stores complete `inspections` document + updates linked `products` stats
   └── Returns structured `InspectionDetailResponse` to React UI
```

---

## 10. Error Handling Strategy

- **Structured Error Envelope:** All API errors return consistent JSON:
  ```json
  {
    "error": {
      "code": "INVALID_IMAGE_FORMAT",
      "message": "Uploaded file must be JPEG, PNG, or WEBP.",
      "details": {},
      "request_id": "req_8f92a1"
    }
  }
  ```
- **Domain Exception Hierarchy (`app/core/exceptions.py`):**
  - `AuthenticationError (401)`, `PermissionDeniedError (403)`, `ResourceNotFoundError (404)`
  - `ValidationException (422)` (Pydantic + file magic-byte / size errors)
  - `OCREngineUnavailableError (503)` (clear message if local Tesseract binary/models are missing)
  - `PipelineProcessingError (500)` (marks inspection status as `FAILED` with diagnostic details while keeping uploaded originals intact for retry).
- **Frontend Error Handling:** Global Axios/Fetch interceptor refreshes expired tokens once, surfaces field-level validation errors inline, and displays actionable toast banners for network/503 errors.

---

## 11. File Storage Strategy

Local filesystem rooted at `backend/storage/` (configurable via `STORAGE_ROOT` in `.env`, excluded from git):

```text
backend/storage/
├── inspections/
│   └── {inspection_id}/
│       ├── raw/
│       │   └── {image_id}.{ext}          # Immutable original upload (SHA-256 hashed)
│       ├── preprocessed/
│       │   └── {image_id}_proc.png       # Deskewed / CLAHE enhanced image fed to OCR
│       ├── annotated/
│       │   └── {image_id}_ann.png        # Evidence overlay image with rule boxes
│       ├── crops/
│       │   └── {field_key}.png           # Cropped declaration regions for PDF/DOCX
│       └── reports/
│           ├── {inspection_code}.pdf     # Generated ReportLab compliance dossier
│           └── {inspection_code}.docx    # Generated python-docx editable notice/report
└── temp/                                 # Transient staging cleaned on completion
```

- Files are **never** served directly as public static directories; instead, authenticated FastAPI endpoints stream files after verifying path containment (`Path.resolve().is_relative_to(STORAGE_ROOT)`) and user permissions.

---

## 12. Complete Proposed Folder Structure

```text
NYAYAVISION/
├── docs/
│   └── ARCHITECTURE.md
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                          # FastAPI app, lifespan, CORS, exception handlers
│   │   ├── core/
│   │   │   ├── __init__.py
│   │   │   ├── config.py                    # Settings (Mongo URI, JWT secrets, Tesseract path, storage)
│   │   │   ├── database.py                  # Motor async MongoDB connection + index creation
│   │   │   ├── exceptions.py                # Custom domain exceptions & JSON error handlers
│   │   │   └── security.py                  # Argon2 hashing, JWT encode/decode, RBAC dependencies
│   │   ├── schemas/
│   │   │   ├── __init__.py
│   │   │   ├── common.py                    # Pagination, ErrorResponse, HealthResponse
│   │   │   ├── auth.py                      # Login, Token, UserCreate/Update/Public
│   │   │   ├── product.py                   # ProductCreate/Update/Response
│   │   │   ├── inspection.py                # Upload metadata, Calibration, OCRBlock, InspectionDetail
│   │   │   ├── compliance.py                # DeclarationItem, FontMetrics, RuleResult, Override
│   │   │   ├── rule.py                      # LegalRuleCreate/Update/Response
│   │   │   └── analytics.py                 # Dashboard KPIs, chart series schemas
│   │   ├── knowledge_base/
│   │   │   ├── lm_rules_2011.json           # Canonical Legal Metrology (PC) Rules, 2011 dataset
│   │   │   ├── units_schedules.json         # SI units, Second/Fourth Schedules, Rule 7 font table
│   │   │   └── seeder.py                    # Idempotent rule + default user bootstrap seeder
│   │   ├── services/
│   │   │   ├── __init__.py
│   │   │   ├── auth_service.py              # Login, user lookup, audit logging
│   │   │   ├── storage_service.py           # Safe local storage, SHA-256, path confinement
│   │   │   ├── preprocessing_service.py     # OpenCV quality metrics, deskew, CLAHE
│   │   │   ├── ocr_service.py               # BaseOCREngine + TesseractOCRProvider + PaddleOCRProvider + barcode
│   │   │   ├── declaration_service.py       # Anchor/regex/fuzzy declaration extraction
│   │   │   ├── font_readability_service.py  # Rule 7 px/mm height & WCAG contrast analysis
│   │   │   ├── rule_engine_service.py       # Deterministic rule evaluator & score calculator
│   │   │   ├── evidence_service.py          # Annotated PNGs & declaration crops
│   │   │   ├── report_service.py            # ReportLab PDF & python-docx DOCX builders + overrides
│   │   │   ├── product_service.py           # Product SKU repository & inspection linking
│   │   │   ├── inspection_service.py        # Orchestrator + CRUD + re-evaluation
│   │   │   ├── analytics_service.py         # MongoDB aggregation pipelines
│   │   │   └── admin_service.py             # User/rule admin & audit log queries
│   │   └── api/
│   │       ├── __init__.py
│   │       ├── deps.py                      # CurrentUser, require_roles([...])
│   │       └── v1/
│   │           ├── __init__.py
│   │           ├── router.py                # Aggregates all v1 routers
│   │           ├── health.py
│   │           ├── auth.py
│   │           ├── analytics.py
│   │           ├── inspections.py
│   │           ├── reports.py
│   │           ├── products.py
│   │           ├── rules.py
│   │           └── admin.py
│   ├── tests/
│   │   ├── conftest.py
│   │   ├── fixtures/
│   │   ├── test_preprocessing.py
│   │   ├── test_ocr_and_declarations.py
│   │   ├── test_font_readability.py
│   │   ├── test_rule_engine.py
│   │   ├── test_reports_pdf_docx.py
│   │   └── test_api_e2e.py
│   ├── storage/                             # Gitignored local runtime artifacts
│   ├── requirements.txt
│   └── .env.example
├── frontend/
│   ├── index.html
│   ├── package.json
│   ├── tsconfig.json
│   ├── vite.config.ts                       # Dev proxy /api -> http://127.0.0.1:8000
│   ├── tailwind.config.js                   # Custom Navy, White & Gold design tokens
│   └── src/
│       ├── main.tsx
│       ├── App.tsx
│       ├── index.css
│       ├── types/
│       │   ├── auth.ts
│       │   ├── product.ts
│       │   ├── inspection.ts
│       │   ├── rule.ts
│       │   └── analytics.ts
│       ├── api/
│       │   ├── client.ts                    # Axios/Fetch instance with JWT & refresh interceptor
│       │   ├── authApi.ts
│       │   ├── analyticsApi.ts
│       │   ├── inspectionsApi.ts
│       │   ├── reportsApi.ts
│       │   ├── productsApi.ts
│       │   ├── rulesApi.ts
│       │   └── adminApi.ts
│       ├── context/
│       │   └── AuthContext.tsx
│       ├── components/
│       │   ├── common/                      # DataTable, StatusBadge, Modal, FileDropzone, LoadingState
│       │   ├── layout/                      # AppShell, NavySidebar, TopBar, RoleRoute
│       │   ├── dashboard/                   # KPICard, ViolationsBarChart, CompliancePieChart, TrendChart
│       │   ├── scanner/                     # PanelUploader, CalibrationPanel, ProductSelector
│       │   ├── evidence/                    # InteractiveCanvasViewer, LayerToggles, ZoomToolbar
│       │   ├── compliance/                  # DeclarationsPanel, RuleAuditList, FontContrastTable
│       │   └── reports/                     # ReportEditorPanel, OverrideModal, ExportActions
│       └── pages/
│           ├── LoginPage.tsx
│           ├── DashboardPage.tsx
│           ├── ProductScanPage.tsx
│           ├── InspectionsListPage.tsx
│           ├── InspectionDetailPage.tsx
│           ├── ProductsRepositoryPage.tsx
│           ├── ProductDetailPage.tsx
│           ├── RulesLibraryPage.tsx
│           ├── AdminRulesPage.tsx
│           ├── AdminUsersPage.tsx
│           └── AdminAuditLogsPage.tsx
├── scripts/
│   ├── start-dev.ps1                        # Local launcher for MongoDB check + FastAPI + Vite
│   ├── check-env.ps1                        # Verifies Python, Node, MongoDB, Tesseract OCR
│   └── generate_test_labels.py              # Generates synthetic compliant/non-compliant test packages
├── .gitignore
└── README.md
```

---

## 13. Pre-Implementation Environment Note

During workspace inspection, **MongoDB (`v8.2.3`)**, **Node (`v22.14.0`)**, and **Python (`3.13.5`)** were verified running, while the **`tesseract` CLI binary was not yet installed**. Before running OCR in Phase 2, we will install Tesseract OCR locally via Windows `winget` (`UB-Mannheim.TesseractOCR`) or verify `paddleocr` compatibility with Python 3.13, and confirm connectivity via `/api/v1/health`.
