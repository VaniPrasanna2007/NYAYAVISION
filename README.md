# NYAYA VISION

**Team:** NYAYA TECH  
**Tagline:** *Capture. Extract. Verify. Comply.*  
**Conversational Assistant:** *NYAYA SAHAYAK*  
**Domain:** AI-Powered Legal Metrology & Packaged Commodity Compliance Screening (`Legal Metrology Act, 2009` & `Legal Metrology (Packaged Commodities) Rules, 2011`)

NYAYA VISION is a locally runnable, full-stack compliance inspection platform that accepts multi-surface product photographs, runs OpenCV quality assessment and local offline multi-engine OCR (`PaddleOCR PP-OCRv5`, `RapidOCR`, and `EasyOCR`), extracts statutory declarations across English/Hindi/Telugu packaging, evaluates explainable Legal Metrology rules pinned to versioned Gazette snapshots, renders zoomable highlighted evidence traces, records independent reviewer decisions, logs consumer suspicious-product reports, tracks brand/category analytics, and generates **PDF** and **editable DOCX** inspection dossiers.

> **Legal Safety Notice:** Automated OCR extraction and technical compliance findings constitute preliminary screening support — **not** an official Government of India compliance certificate or binding legal determination. Rules pending formal verification by qualified legal counsel against preserved official Gazette PDFs are explicitly labeled `PENDING_LEGAL_REVIEW`.

---

## Architecture Diagram

```mermaid
flowchart LR
    Web["React 19 + TS + Vite<br/>EN / TE / HI + TTS + 5-Step Onboarding<br/>360px Mobile & Desktop"] --> API["FastAPI + Security Layer<br/>Argon2 + JWT HS256 + Sliding-Window HTTP 429<br/>Consumer / Viewer / Inspector / Reviewer / Admin"]
    API --> Vision["OpenCV Quality & Preprocessing<br/>+ Multi-Engine OCR (Paddle / Rapid / EasyOCR)"]
    Vision --> Engine["Declaration Normalizer &<br/>Explainable Rule Engine (14 Active Rules)"]
    Engine --> Outputs["ReportLab PDF (<5s) / DOCX,<br/>Analytics, Consumer Triage & Audit Logs"]
    API --> DB["MongoDB (nyaya_vision) + Isolated Local Storage"]
```

Detailed component architecture and module contracts are documented in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

---

## Technology Stack

| Layer | Technology |
|---|---|
| **Frontend UI** | React 19, TypeScript, Vite 6, Tailwind CSS 4, Recharts, Lucide Icons (`http://localhost:5173`), shared EN/TE/HI translations, Web Speech + backend TTS, 5-step onboarding |
| **Backend API** | Python 3.11–3.13, FastAPI, Pydantic v2, Uvicorn (`http://127.0.0.1:8000`) |
| **Database** | MongoDB Community Edition (`mongodb://localhost:27017`, DB `nyaya_vision`) |
| **Computer Vision** | OpenCV (`opencv-python-headless`), Pillow, NumPy (EXIF orientation, blur, exposure/glare, contrast, skew, safe perspective checks) |
| **Offline OCR** | `PaddleOCR` (`PP-OCRv5` via isolated worker), `RapidOCR` (`rapidocr-onnxruntime`), `EasyOCR` (`en`, `hi`, `te`), `rapidfuzz` |
| **Reports** | ReportLab (`PDF` under 5 seconds target) & `python-docx` (editable `DOCX`) with annotated evidence plates & location provenance |
| **Security & RBAC** | `Argon2` password hashing (`argon2-cffi`), JWT `HS256` with `JTI` revocation, MIME magic-byte upload validation, sliding-window HTTP `429` rate limiting, `audit_logs`, 5-role RBAC |

---

## Prerequisites & One-Command Setup

### Prerequisites
- **Python** `3.11` – `3.13`
- **Node.js & npm** `20.x` or `22.x`
- **MongoDB Community Edition** `7.x` or `8.x` (running on `127.0.0.1:27017`), **or** Docker + Docker Compose

### Option A: One-Command Native Setup
- **Windows:** Double-click `start_windows.bat` or run:
  ```powershell
  .\start_windows.ps1
  # Non-destructive health verification:
  .\start_windows.ps1 -SmokeTest
  ```
- **Linux / macOS:**
  ```bash
  chmod +x start_linux.sh && ./start_linux.sh
  # Non-destructive health verification:
  ./start_linux.sh --smoke-test
  ```

### Option B: Docker Compose Setup
```bash
docker compose up --build
```
*(Starts `mongodb`, `backend` on `:8000`, and `frontend` on `:5173` with container healthchecks. Refer to [SETUP.md](SETUP.md) for manual fresh-clone setup.)*

Default local URLs:
- **Web Interface:** `http://localhost:5173`
- **Swagger OpenAPI Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/api/v1/health`

---

## Environment Variables (`backend/.env`)

Copy [backend/.env.example](backend/.env.example) to `backend/.env` before startup (never commit `.env` or secrets):
- `APP_ENV`, `MONGODB_URI`, `MONGODB_DB` — Environment & MongoDB connection (`nyaya_vision`).
- `JWT_SECRET_KEY`, `JWT_ALGORITHM`, `ACCESS_TOKEN_EXPIRE_MINUTES` — Signing secret (required non-placeholder `>= 32` chars in `production`/`staging`).
- `ENABLE_DEV_USER_SEED`, `ENABLE_DEMO_LOGIN_HINT`, `DEMO_CREDENTIALS_JSON` — Must remain `false` outside local dev tests.
- `CORS_ORIGINS`, `MAX_IMAGE_SIZE_BYTES`, `MIN_IMAGE_DIMENSION_PX`, `MAX_IMAGE_DIMENSION_PX`, `MAX_IMAGES_PER_SCAN` — CORS & upload bounds.
- `OCR_LOW_CONFIDENCE_THRESHOLD`, `TESSERACT_CMD` — OCR thresholds and optional binary path.
- `RATE_LIMIT_ENABLED`, `RATE_LIMIT_WINDOW_SECONDS`, `RATE_LIMIT_AUTH_PER_MIN`, `RATE_LIMIT_SCAN_PER_MIN`, `RATE_LIMIT_REPORT_PER_MIN`, `RATE_LIMIT_CONSUMER_PER_MIN`, `RATE_LIMIT_SAHAYAK_PER_MIN` — Sliding-window rate limiting (`HTTP 429` + `Retry-After`).
- `LLM_PROVIDER`, `LLM_API_KEY`, `LLM_MODEL`, `LLM_BASE_URL` — Optional NYAYA SAHAYAK cloud LLM configuration (runs offline in local grounded RAG mode when unset).

---

## Role-Based Access Control (RBAC)

| Role | Scope & Permissions |
|---|---|
| **Consumer (`consumer`)** | Submit suspicious-product reports (`POST /api/v1/consumer-reports`), view own reports (`HTTP 403` on other consumers' reports or private inspections), use NYAYA SAHAYAK |
| **Viewer (`viewer`)** | Read-only analytics/product/rule views where permitted; can also submit/view own consumer reports; barred from Inspector/Reviewer/Admin mutations (`HTTP 403`) |
| **Inspector (`inspector`)** | Capture/upload multi-surface scans (with honest `LocationCapture` metadata), run OCR & rules, manage escalated consumer reports, generate PDF/DOCX reports (`HTTP 403` on Reviewer-only approval of own inspections) |
| **Reviewer (`reviewer`)** | Claim unassigned `IN_REVIEW` scans, verify findings against evidence bounding boxes, approve/return/reopen inspections, generate reports; never auto-promoted to Admin |
| **Admin (`admin`)** | Provisioned explicitly via `python backend/scripts/create_admin.py` (refuses promoting existing Reviewer accounts); manages rule snapshots & views complete protected `audit_logs` (`GET /api/v1/admin/audit-logs`) |

---

## Run, Test & Build Commands

### Backend Tests & Coverage
```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
.\.venv\Scripts\python.exe -m pytest --cov=app --cov-report=term-missing -v
```

### Benchmark & Evaluation Scripts
```powershell
cd backend
.\.venv\Scripts\python.exe eval/evaluate_r1_accuracy.py --fresh
.\.venv\Scripts\python.exe eval/evaluate_r2_rules.py
.\.venv\Scripts\python.exe eval/evaluate_sahayak_conversations.py
```

### Frontend Typecheck, Build & Browser Verification
```powershell
cd frontend
npm run typecheck
npm run build
npm run test:r1
node r5.browser.mjs
```

---

## Troubleshooting

- **MongoDB Connection Refused:** Confirm `MongoDB` (`mongod` on `127.0.0.1:27017`) is running and matches `MONGODB_URI` in `backend/.env`.
- **Port `8000` or `5173` Already in Use:** Stop stale `uvicorn` / `vite` processes before running `start_windows.ps1` or `start_linux.sh`.
- **Vite API Proxy:** Dev UI proxies `/api/*` to `http://127.0.0.1:8000`; set `VITE_API_PROXY_TARGET` if running backend elsewhere.
- **No Device TTS Voice in Headless / Minimal Environments:** NYAYA VISION falls back cleanly to `/api/v1/sahayak/tts` or displays an accessible visual fallback banner without crashing.

---

## Repository Structure

```text
NYAYAVISION/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # auth, rules, inspections, ocr, evidence, reports, analytics, products, consumer_reports, admin, sahayak
│   │   ├── core/            # config (.env), MongoDB indexes, Argon2/JWT security, rate_limit, categories, datetime_utils
│   │   ├── knowledge_base/  # Gazette PDFs, manifest, Legal Metrology rules JSON, idempotent seeder
│   │   ├── schemas/         # Pydantic v2 contracts
│   │   └── services/        # preprocessing, Paddle/Rapid/EasyOCR, declarations, evidence/rule engine, PDF/DOCX reports, analytics, consumer reports, sahayak
│   ├── eval/                # R1, R2 & NYAYA SAHAYAK evaluation scripts & manifests
│   ├── scripts/             # init_db.py, seed_rules.py, create_admin.py
│   ├── storage/             # Local isolated scan, report, and consumer report storage (gitignored)
│   ├── tests/               # Pytest automated test suite
│   ├── .env.example
│   └── requirements.txt
├── frontend/
│   ├── src/                 # Pages, API clients, EN/TE/HI i18n, TTS, 5-step onboarding, components
│   ├── r5.browser.mjs       # Playwright R5 localization, TTS, onboarding, WCAG & 360px responsive suite
│   └── package.json
├── docs/                    # Architecture, Gazette legal audit, evaluation & Phase-2 acceptance reports
├── docker-compose.yml
├── README.md
├── SETUP.md
├── start_windows.ps1
├── start_windows.bat
└── start_linux.sh
```
