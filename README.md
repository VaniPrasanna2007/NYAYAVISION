# NYAYA VISION

**Team:** NYAYA TECH • **Problem Statement:** SIH26034  
**Domain:** AI-Powered Legal Metrology & Packaged Commodity Compliance Screening (`Legal Metrology Act, 2009` & `Legal Metrology (Packaged Commodities) Rules, 2011`)

NYAYA VISION is a locally runnable, full-stack compliance inspection platform that accepts multi-surface product photographs, runs OpenCV quality assessment and local offline OCR, extracts statutory declarations, evaluates rules pinned to versioned Gazette snapshots, renders zoomable highlighted evidence traces, records reviewer decisions, and generates **PDF** and **editable DOCX** inspection dossiers.

> **Legal Safety Notice:** Automated OCR extraction and technical compliance findings constitute preliminary screening support—**not** an official Government of India compliance certificate or binding determination. Rules pending formal legal verification against preserved official Gazette PDFs are explicitly labeled `PENDING_LEGAL_REVIEW`.

---

## Architecture & Technology Stack

| Layer | Technology |
|---|---|
| **Frontend UI** | React 19, TypeScript, Vite 6, Tailwind CSS 4, Recharts, Lucide Icons (`http://localhost:5173`) |
| **Backend API** | Python 3.11+, FastAPI, Pydantic v2, Uvicorn (`http://127.0.0.1:8000`) |
| **Database** | MongoDB Community Edition (`mongodb://localhost:27017`, DB `nyaya_vision`) |
| **Computer Vision** | OpenCV (`opencv-python-headless`), Pillow, NumPy (EXIF orientation, cropping, denoising, CLAHE, deskewing, Laplacian blur & contrast metrics) |
| **Offline OCR** | RapidOCR (`rapidocr-onnxruntime` PP-OCRv4 ONNX — zero cloud APIs) + `rapidfuzz` |
| **Reports** | ReportLab (`PDF`) & `python-docx` (editable `DOCX`) with annotated evidence plates & supporting photo attachments |
| **Security & RBAC** | JWT HS256 (JTI revocation), Argon2 password hashing, MIME magic-byte upload validation, 4-role RBAC |

Detailed architecture documentation is in [ARCHITECTURE.md](file:///c:/Users/vanip/Downloads/NYAYAVISION/docs/ARCHITECTURE.md).

---

## Quick Start (Local Demo)

Follow **[SETUP.md](file:///c:/Users/vanip/Downloads/NYAYAVISION/SETUP.md)** for full fresh-clone prerequisites, or launch directly once Python 3.11+, Node.js 20+, and MongoDB Community Edition are installed:

- **Windows:** Double-click `start_windows.bat` or run `.\start_windows.ps1`
- **Linux:** Run `chmod +x start_linux.sh && ./start_linux.sh`

Default local URLs:
- **Web Interface:** `http://localhost:5173`
- **Swagger OpenAPI Docs:** `http://127.0.0.1:8000/docs`
- **Health Check:** `http://127.0.0.1:8000/api/v1/health`

---

## Role-Based Access Control (RBAC)

Users authenticate via JWT + Argon2 credentials provisioned in MongoDB (initial local admin/inspector/reviewer/viewer accounts can be managed via `backend/scripts/init_db.py` and the Admin portal):

| Role | Permissions |
|---|---|
| **Administrator** | Full access: users, legal rules & snapshots, inspections, reports, settings |
| **Inspector** | Upload product scans, run OCR & rule checks, add comments/notes, generate reports |
| **Reviewer** | Override finding verification status, approve/return/reopen inspections, generate reports |
| **Viewer** | Read-only access to dashboard analytics, inspections, products, rules, and reports |

---

## Core Modules

1. **Multi-Surface Image Upload & OpenCV Quality Engine (`/scan`)**: Upload up to 6 surfaces (`front`, `back`, `left`, `right`, `top`, `bottom`), optional PDP crop, DPI/PDP physical calibration, blur/brightness/glare/contrast metrics, SHA-256 duplicate prevention, unmodified raw retention.
2. **Local OCR & Declaration Extractor (`/inspections/:scanId/ocr`)**: Line-level bounding boxes, extraction across Product Name, MRP (+ inclusive tax phrase), Net Quantity (+ prohibited qualifier checks), Unit Sale Price, MFD/PKD date, Best Before, Manufacturer/Packer/Importer address (+ 6-digit PIN), Consumer Care, Country of Origin, cross-side conflict flags, and separate manual corrections.
3. **Versioned Legal Metrology Knowledge Base (`/rules`, `/admin`)**: Stores official Gazette notifications & PDFs (`LM Act 2009`, `PCR 2011` and amendments up to 2025 Second Amendment `G.S.R. 881(E)`), effective-date filtering, and immutable scan rule snapshots.
4. **Evidence & Legal Traceability Viewer (`/inspections/:scanId/evidence`)**: Zoomable/pannable original & preprocessed canvases with color-coded bounding boxes (`Verified`, `Potential Issue`, `Unreadable`, `Review Required`), inspector comments, and full review history.
5. **PDF & Editable DOCX Compliance Reports**: Versioned (`v1`, `v2`, ...) multi-section reports distinguishing **Automated** vs. **Reviewer-Confirmed** findings, supporting photo attachments, annotated evidence images, Gazette citations, and explicit non-certificate disclaimers.
6. **Live Dashboard, Inspection Management & Product Repository (`/`, `/inspections`, `/products`)**: Real-time MongoDB aggregations, Recharts charts, paginated multi-filter search, audit ledger, and per-product scan/report history.

---

## Real-World Product Scanning & Verification Testing

Upload **original photographs of real Indian market products** (such as Lay's, Parle-G, Britannia, Amul, Tata, Fortune, or Aashirvaad) in the **Scan & Upload** workspace (`backend/tests/sample_dataset/` holds documentation on capturing front/back/side photographs and recording image provenance — never synthetic packaging).

Run the isolated automated verification suite (creates `TEST`-isolated records in memory and cleans them up on teardown):
```bash
# Backend unit, security, OCR, KB, RBAC, report & E2E tests
cd backend
.\.venv\Scripts\python.exe -m pytest -v

# Frontend TypeScript & production build check
cd ../frontend
npm run typecheck
npm run build
```

---

## Repository Structure

```text
NYAYAVISION/
├── backend/
│   ├── app/
│   │   ├── api/v1/          # FastAPI endpoints (auth, rules, inspections, ocr, evidence, reports, analytics, products, admin)
│   │   ├── core/            # Config (.env), MongoDB indexes, JWT & Argon2 security
│   │   ├── knowledge_base/  # Gazette PDFs, manifest, MVP rules JSON, idempotent seeder
│   │   ├── schemas/         # Pydantic v2 request/response contracts
│   │   └── services/        # OpenCV, RapidOCR, rule engine, annotator, PDF/DOCX builder, storage
│   ├── scripts/             # Standalone init_db.py & seed_rules.py scripts
│   ├── storage/             # Local scan image & report storage (ignored in git)
│   ├── tests/               # Pytest suites + sample_dataset/
│   ├── .env.example         # Backend configuration template
│   └── requirements.txt
├── frontend/
│   ├── src/                 # React pages, API clients, reusable UI & report components
│   ├── .env.example         # Frontend Vite proxy config template
│   └── package.json
├── docs/ARCHITECTURE.md
├── .gitignore
├── README.md
├── SETUP.md
├── start_windows.ps1
├── start_windows.bat
└── start_linux.sh
```
