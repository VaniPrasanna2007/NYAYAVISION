# NYAYA VISION — Local Setup & Deployment Guide

This guide walks through setting up **NYAYA VISION** from a fresh clone on **Windows 10/11** or **Linux** using 100% local open-source components (no paid cloud APIs).

---

## 1. Prerequisites

| Component | Recommended Version | Purpose |
|---|---|---|
| **Python** | `3.11` – `3.13` | FastAPI backend, OpenCV preprocessing, RapidOCR ONNX, PDF/DOCX reports |
| **Node.js & npm** | `20.x` or `22.x` | React 19 + Vite + TypeScript + Tailwind CSS frontend |
| **MongoDB Community Edition** | `7.x` or `8.x` | Local NoSQL database (`mongodb://localhost:27017`, DB `nyaya_vision`) |
| **Tesseract OCR** *(Optional)* | `5.x` | Optional fallback/auxiliary binary; **RapidOCR ONNX works out of the box via pip** |

---

## 2. Installing MongoDB Community Edition

### Windows
1. Download and install **MongoDB Community Server** (with *Install MongoDB as a Service* checked) from the official MongoDB Download Center.
2. Verify the service is running in PowerShell:
   ```powershell
   Get-Service MongoDB
   # If stopped:
   Start-Service MongoDB
   ```

### Linux (Ubuntu / Debian)
1. Install `mongodb-org` per MongoDB's official repository instructions.
2. Enable and start `mongod`:
   ```bash
   sudo systemctl enable --now mongod
   sudo systemctl status mongod
   ```

---

## 3. Fresh-Clone Configuration

### Step 3.1 — Backend Environment & Dependencies
```bash
cd backend
python -m venv .venv
```
Activate the virtual environment:
- **Windows PowerShell:** `.\.venv\Scripts\Activate.ps1`
- **Linux/macOS:** `source .venv/bin/activate`

Install Python dependencies and verify:
```bash
pip install --upgrade pip
pip install -r requirements.txt
pip check
```

Create your local environment file from the template (never commit `.env`):
- **Windows:** `copy .env.example .env`
- **Linux:** `cp .env.example .env`

Edit `backend/.env` if needed and set a strong `JWT_SECRET_KEY` before non-local deployment.

### Step 3.2 — Local Image Storage & Offline OCR
- **Local Storage:** Uploaded unmodified originals (`raw/`), user-cropped surfaces (`cropped/`), OpenCV preprocessed images (`preprocessed/`), highlighted evidence images (`annotated/`), supporting photographs (`supporting/`), and PDF/DOCX reports (`reports/`) are written under `backend/storage/inspections/<scan_id>/`.
- **Offline OCR:** `rapidocr-onnxruntime` and `onnxruntime` install automatically from `requirements.txt` and run offline on CPU. If you also want `pytesseract` enabled, install the Tesseract OS binary and set `TESSERACT_CMD` in `backend/.env`.

### Step 3.3 — Initialize MongoDB & Seed Legal Metrology Rules
Run the standalone initialization and rule-seeding scripts:
```bash
python scripts/init_db.py
python scripts/seed_rules.py
```
This creates all MongoDB collections and indexes, provisions local `storage/`, seeds the 4 RBAC demo accounts, stores the preserved official Legal Metrology Gazette PDFs manifest (`sources_manifest.json`), seeds initial rules (`mvp_rules_subset.json`), and captures an immutable baseline `RuleSetSnapshot`.

*(Note: Add `--force` to `seed_rules.py` to insert any missing rules without modifying existing rules or historical snapshots.)*

### Step 3.4 — Frontend Dependencies
```bash
cd ../frontend
npm install
npm run typecheck
npm run build
```

---

## 4. Quick One-Command Startup

### Windows
Double-click **`start_windows.bat`** or run from PowerShell at the repository root:
```powershell
.\start_windows.ps1
```
Run a non-blocking verification check (starts both servers, checks `/api/v1/health` and UI `:5173`, then stops cleanly):
```powershell
.\start_windows.ps1 -SmokeTest
```

### Linux
```bash
chmod +x start_linux.sh
./start_linux.sh
# Or verification smoke check:
./start_linux.sh --smoke-test
```

### Docker Compose (All-in-One Containerized Setup)
```bash
docker compose up --build
```

### Explicit Admin Provisioning (Optional)
Create or promote a dedicated `admin` account safely from CLI without altering `reviewer` accounts:
```bash
cd backend
.\.venv\Scripts\python.exe scripts/create_admin.py --email admin@nyayavision.in --full-name "System Admin" --password "<strong-password>"
```

Once running:
- **Frontend Web App:** `http://localhost:5173`
- **Backend FastAPI Docs (Swagger):** `http://127.0.0.1:8000/docs`
- **Health Check Endpoint:** `http://127.0.0.1:8000/api/v1/health`

---

## 5. Scanning Genuine Product Photographs & Running Isolated Tests

### Capturing Real Product Photographs for Screening
1. Photograph an actual Indian retail packaged commodity using a mobile camera (capturing `front`, `back`, and relevant `side`/`top` panels clearly without motion blur or flash glare).
2. In **Scan & Upload**, enter the product details along with **Image Provenance Metadata** (source type such as Mobile Camera Capture or Public URL, source URL if external, owner, collection date, and usage permission confirmation).
3. Upload the original unmodified photographs and run OpenCV quality scoring, local offline OCR, Legal Metrology rule verification, and PDF/DOCX report export.

> **Important:** Never generate or present synthetic product images as genuine retail products, and never assume publicly viewable web images are free to reuse without confirming usage permissions.

### Run Automated Verification Tests (Isolated from Real Inspections)
```bash
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## 6. Troubleshooting
- **MongoDB Connection Error:** Verify `mongod` is listening on `127.0.0.1:27017` and matches `MONGODB_URI` in `backend/.env`.
- **Port `8000` or `5173` Already in Use:** Stop any previous `uvicorn` or `vite` process before re-running `start_windows.ps1` or `start_linux.sh`.
- **Vite Proxy Issues:** Vite automatically proxies `/api/*` requests from `localhost:5173` to `http://127.0.0.1:8000`. Override with `VITE_API_PROXY_TARGET` if running backend elsewhere.
