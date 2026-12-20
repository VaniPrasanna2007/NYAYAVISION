# NYAYA VISION — System Architecture

**Project:** NYAYA VISION — Legal Metrology Compliance Screening & Consumer Verification Platform  
**Tagline:** *Capture. Extract. Verify. Comply.*  
**Conversational Assistant:** *NYAYA SAHAYAK*

---

## 1. High-Level Architecture Diagram

```mermaid
flowchart TB
    subgraph Client["Frontend (React 18 + TypeScript + Vite + Tailwind CSS)"]
        UI_Auth["Login & Role Switcher (Consumer / Viewer / Inspector / Reviewer / Admin)"]
        UI_Scan["Product Scan Workspace (Front / Back / Side, Blur & Retake Guard)"]
        UI_Review["Reviewer Queue & Evidence Viewer (Rule Findings + Bounding Boxes)"]
        UI_Reports["Inspection PDF/DOCX Reports & Brand/Category Analytics (Recharts)"]
        UI_Consumer["Consumer Suspicious-Product Reporting Portal"]
        UI_Sahayak["NYAYA SAHAYAK AI Chat (Multilingual + Voice I/O + Label Attachment)"]
        UI_A11y["R5 Accessibility Shell (EN / TE / HI i18n, Web Speech + Server TTS, 5-Step Onboarding, 360px+ Responsive)"]
    end

    subgraph Security["API Security & RBAC Layer (FastAPI)"]
        RateLimit["Sliding-Window Rate Limiter (HTTP 429 + Retry-After)"]
        RBAC["Argon2 Password Hashing, HS256 JWT + JTI Revocation, Role Guards"]
        Audit["Immutable Admin Audit Log Middleware (audit_logs)"]
    end

    subgraph Services["Backend Application Services (Python + FastAPI)"]
        Preproc["Image Quality & Preprocessing (Blur, Glare, Skew, Crop, Safe Perspective)"]
        OCR["Multi-Engine OCR Pipeline (PaddleOCR PP-OCRv5 + RapidOCR + EasyOCR EN/HI/TE)"]
        Decl["Declaration Normalizer & Multi-Side Price/Entity Disambiguation"]
        Rules["Explainable Legal Metrology Rule Engine (14 Active Rules + Gazette Snapshots)"]
        ReportGen["ReportLab PDF (< 5s Target) & python-docx Export + Evidence Annotator"]
        AnalyticsSvc["MongoDB Aggregation Analytics (Brand, Category, Status, Location)"]
        ConsumerSvc["Consumer Suspicious-Product Triage Service (CR-YYYYMMDD-XXXXXX)"]
        SahayakSvc["NYAYA SAHAYAK Grounded RAG + Optional Cloud LLM (EN / TE / HI)"]
    end

    subgraph Persistence["Storage & Database Layer"]
        Mongo["MongoDB (users, legal_rules, source_documents, inspections, products, consumer_reports, audit_logs, sahayak_conversations)"]
        Disk["Local File Storage (raw/, preprocessed/, annotated/, reports/, consumer_reports/, legal_sources/)"]
    end

    Client --> Security
    Security --> Services
    Services --> Persistence
    Preproc --> OCR --> Decl --> Rules --> ReportGen
    Rules --> AnalyticsSvc
    ConsumerSvc --> Persistence
    SahayakSvc --> OCR
    SahayakSvc --> Rules
```

---

## 2. Core Design Principles & Compliance Boundaries

1. **Preliminary Screening Only (No Automated Legal Verdicts):**
   - Automated checks classify each rule strictly across 8 explicit states (`APPEARS_CORRECT`, `NOT_DETECTED`, `POTENTIAL_ISSUE`, `CONFLICT_DETECTED`, `MANUAL_CHECK`, `EVIDENCE_INSUFFICIENT`, `UNREADABLE`, `NOT_APPLICABLE`).
   - Low-confidence fields or single-side gaps never produce false statutory violations; they route to `MANUAL_CHECK` or `EVIDENCE_INSUFFICIENT`.
   - Legal Metrology (Packaged Commodities) Rules, 2011 checks remain strictly separated from FSSAI nutritional/safety scope, and all 14 active rules carry accurate verification statuses (`PENDING_LEGAL_REVIEW` until signed off by qualified legal counsel).
2. **Evidence & Immutability Integrity:**
   - Raw product photographs (`raw/`), SHA-256 content hashes, original OCR strings, and human corrections are stored side-by-side without overwriting raw OCR evidence.
   - Server-generated timestamps and explicit `LocationCapture` permission states (`granted`, `denied`, `unavailable`, `not_requested`) preserve audit honesty without fabricating coordinates.
   - Inspection creators are strictly barred (`HTTP 403`) from claiming or approving their own scans (`IN_REVIEW` -> `APPROVED` / `RETURNED`).
3. **Role-Based Access Control (R4):**
   - **Consumer (`consumer`) & Read-Only Viewer (`viewer`):** Can use NYAYA SAHAYAK and submit/view their own suspicious-product reports (`HTTP 403` on private inspections or cross-consumer reports). Existing read-only Viewer analytics/repository endpoints remain backward-compatible where permitted.
   - **Inspector (`inspector`):** Captures product photos, runs OCR & rule evaluations, reviews escalated consumer reports, and generates inspection PDF/DOCX reports.
   - **Reviewer (`reviewer`):** Claims unassigned inspections, audits findings against evidence bounding boxes, adds comments, and approves or returns inspections. Not auto-promoted to Admin.
   - **Admin (`admin`):** Provisioned cleanly via controlled CLI (`backend/scripts/create_admin.py` or explicit admin seed/creation — refuses Reviewer auto-promotion), manages legal rule snapshots, and inspects the complete `audit_logs` stream (`HTTP 403` for non-admin roles).
4. **Multilingual & Accessible Experience (R5):**
   - Shared EN/TE/HI UI translation dictionary (`frontend/src/i18n/translations.ts`) paired with `html[lang]` synchronization.
   - Client Web Speech (`en-IN`, `te-IN`, `hi-IN`) + backend TTS fallback + visual status fallback when voices are unavailable.
   - Mobile-first `360px`–`1280px` layout hygiene, semantic dialogs (`role="dialog"`), labeled controls, keyboard navigation, and replayable 5-step onboarding.

---

## 3. Repository Layout

- `backend/app/api/v1/` — FastAPI v1 routers: `auth.py`, `rules.py`, `inspections.py`, `ocr.py`, `evidence.py`, `products.py`, `analytics.py`, `admin.py`, `reports.py`, `consumer_reports.py`, `sahayak.py`.
- `backend/app/services/` — Business logic for preprocessing, multi-engine OCR (`ocr_service.py`, `paddle_bridge.py`, `paddle_worker.py`), declaration parsing, Legal Metrology rule evaluation (`evidence_service.py`, `rule_kb_service.py`), ReportLab/python-docx reporting (`report_service.py`), analytics, consumer reporting, and NYAYA SAHAYAK RAG/chat.
- `backend/app/core/` — Configuration, MongoDB motor client, PBKDF2/JWT security helpers, sliding-window rate limiter (`rate_limit.py`), and category/datetime utilities.
- `backend/eval/` — Reproducible benchmarks for R1 label extraction, R2 controlled rule validation, and R5/NFR NYAYA SAHAYAK evaluation.
- `backend/tests/` — Automated pytest verification suite covering R1–R5, RBAC, rate limiting, PDF generation, and full E2E flows.
- `frontend/src/pages/` — Role-aware screens for Login, Inspector Dashboard, Product Scan, Evidence Viewer, Reviewer Queue/History, Analytics, Reports, Products Repository, Consumer Reports, Admin Portal/Rules, Profile, and NYAYA SAHAYAK.
- `docs/` — Gazette verification audit (`LEGAL_RULE_VERIFICATION_AUDIT.md`), capture protocol, demo guide, and Phase-2 acceptance reports.
