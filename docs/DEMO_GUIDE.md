# NYAYA VISION — Operational Demonstration Runbook

**System:** NYAYA VISION (AI-Assisted Legal Metrology Packaged Commodity Label Screening Platform)  
**Built by:** Team NYAYA TECH  
**Statutory Scope:** Legal Metrology Act, 2009 & Legal Metrology (Packaged Commodities) Rules, 2011 (5 Active Packaged Food Categories)

---

## 1. Local Startup

1. Ensure **MongoDB Community Edition** is running on `mongodb://localhost:27017` (`nyaya_vision`).
2. **Backend (FastAPI — `http://127.0.0.1:8000`):**
   ```powershell
   cd backend
   .\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. **Frontend (Vite + React — `http://localhost:5173`):**
   ```powershell
   cd frontend
   npm run dev
   ```

## 2. Role Credentials (Local Development Accounts)

| Role | Email | Password | Primary Capabilities |
|---|---|---|---|
| **Field Inspector** | `inspector@nyayavision.in` | `Inspector@2026!` | Upload Front/Back/Side photos, quality gate, live OCR, manual corrections, PDF/DOCX reports |
| **Legal Metrology Reviewer** | `reviewer@nyayavision.in` | `Reviewer@2026!` | Review Queue (`Pending` / `Assigned to Me`), inspect evidence boxes, Approve or Return inspections |
| **Consumer / Viewer** | `viewer@nyayavision.in` | `Viewer@2026!` | Read-only compliance view + **NYAYA SAHAYAK** multilingual assistant (`English`, `Telugu`, `Hindi`) |
| **Administrator** | `admin@nyayavision.in` | `Admin@2026!` | Manage users, rules, settings, audit trails |

## 3. End-to-End Verification Walkthrough

1. **Login as Inspector** -> navigate to **Scan & Inspect**.
2. Upload genuine **Front**, **Back**, and **Side** packaged food photos (or use **Batch Screening -> Load Sample Batch (5 Products)**).
3. Observe **R1 Image Quality Gate** (`GOOD`, `ACCEPTABLE`, `BLURRED`, `TOO_DARK`, `OVEREXPOSED`, `LOW_RESOLUTION`, `ANGLED_DISTORTED`, `INSUFFICIENT_EVIDENCE`) with non-destructive raw file storage (`raw/` stays bit-identical) and retake recommendations when blurry/dark/glared.
4. Watch automatic **Front -> Back -> Side -> Final Result** streaming OCR + declaration extraction across all 12 statutory fields (`Product Name`, `MRP`, `Net Quantity`, `Manufacturer Name/Address`, `Packer Name/Address`, `Mfg/Pack Date`, `Best Before/Use By`, `Consumer Care Name/Address/Phone/Email`, `Unit Sale Price`, `Country of Origin`), plus real stage latencies (`upload_ms`, `preprocess_ms`, `ocr_ms`, `rule_engine_ms`, `total_ms`).
5. Inspect **R2 Explainable Rule Results**: 8 explicit states (`APPEARS_CORRECT`, `POTENTIAL_ISSUE`, `NOT_DETECTED`, `UNREADABLE`, `CONFLICT_DETECTED`, `MANUAL_CHECK`, `NOT_APPLICABLE`, `EVIDENCE_INSUFFICIENT`), rule citations (`PENDING_LEGAL_REVIEW` preserved), and structured 13-field explanations.
6. Edit an OCR field in **Edit OCR Corrections** -> verify **Targeted Rule Re-Evaluation** updates only impacted rules while keeping original OCR intact separately.
7. Generate **PDF** / **DOCX** report (verify official legal screening disclaimer and zero competition/external branding).
8. Sign in as **Reviewer** (`reviewer@nyayavision.in`) -> claim and review the inspection -> record **Approve** or **Return for Correction** decision.
9. Reproducible Evaluation Scripts (`backend/eval/`):
   - R1 Genuine Packaging Benchmark: `backend\.venv\Scripts\python.exe backend\eval\evaluate_r1_accuracy.py`
   - R2 20-Label Rule Validation Suite: `backend\.venv\Scripts\python.exe backend\eval\evaluate_r2_rules.py`
