from __future__ import annotations

import json
import logging
import re
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from motor.motor_asyncio import AsyncIOMotorDatabase
import pypdf
from rank_bm25 import BM25Okapi

from app.core.config import settings
from app.schemas.sahayak import SahayakCitation

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RagChunk:
    chunk_id: str
    source_type: str  # "legal_rule" | "gazette_pdf" | "project_doc"
    title: str
    text: str
    rule_id: Optional[str] = None
    rule_number: Optional[str] = None
    notification_number: Optional[str] = None
    page_ref: Optional[str] = None
    effective_date: Optional[str] = None
    verification_status: Optional[str] = None
    source_url: Optional[str] = None


_LOCK = threading.Lock()
_CACHED_CHUNKS: Optional[List[RagChunk]] = None
_CACHED_BM25: Optional[BM25Okapi] = None


def _tokenize(text: str) -> List[str]:
    cleaned = re.sub(r"[^a-z0-9\u0900-\u097F\u0C00-\u0C7F]+", " ", (text or "").lower())
    return [tok for tok in cleaned.split() if len(tok) > 1]


def _load_static_chunks() -> Tuple[List[RagChunk], BM25Okapi]:
    chunks: List[RagChunk] = []

    # 1. Seeded structured rules & amendment history (authoritative JSON fallback)
    rules_path = settings.KNOWLEDGE_BASE_DIR / "mvp_rules_subset.json"
    if rules_path.exists():
        try:
            payload = json.loads(rules_path.read_text(encoding="utf-8"))
            for r in payload.get("rules", []):
                amend_text = " ".join(
                    f"{a.get('notification_number', '')} ({a.get('effective_date', '')}): {a.get('summary', '')}"
                    for a in r.get("amendment_history", [])
                )
                combined = (
                    f"{r.get('rule_id', '')} {r.get('rule_number_subrule', '')} {r.get('rule_title', '')}. "
                    f"{r.get('legal_requirement', '')} {amend_text}"
                ).strip()
                chunks.append(
                    RagChunk(
                        chunk_id=f"rule:{r.get('rule_id')}",
                        source_type="legal_rule",
                        title=r.get("rule_title", r.get("rule_id", "Legal Rule")),
                        text=combined,
                        rule_id=r.get("rule_id"),
                        rule_number=r.get("rule_number_subrule"),
                        notification_number=r.get("notification_number"),
                        page_ref=r.get("source_page_number"),
                        effective_date=r.get("effective_from_date"),
                        verification_status=r.get("verification_status"),
                        source_url=r.get("official_source_url"),
                    )
                )
        except Exception as exc:
            logger.warning("Failed indexing mvp_rules_subset.json: %s", exc)

    # 2. Official Gazette PDFs from sources_manifest.json (using pypdf selectable pages)
    manifest_path = settings.KNOWLEDGE_BASE_DIR / "sources_manifest.json"
    if manifest_path.exists():
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            for doc_meta in manifest.get("documents", []):
                fname = doc_meta.get("local_filename", "")
                pdf_path = settings.SOURCES_DIR / fname
                if not pdf_path.exists():
                    continue
                doc_title = doc_meta.get("document_title", fname)
                notif = doc_meta.get("notification_number")
                eff_date = doc_meta.get("effective_date")
                url = doc_meta.get("official_source_url")
                # Always add manifest metadata chunk even if PDF pages are scanned images
                chunks.append(
                    RagChunk(
                        chunk_id=f"manifest:{fname}",
                        source_type="gazette_pdf",
                        title=doc_title,
                        text=(
                            f"{doc_title} Notification {notif or ''} publication {doc_meta.get('publication_date', '')} "
                            f"effective {eff_date or ''} status {doc_meta.get('legal_status', '')}"
                        ),
                        notification_number=notif,
                        page_ref=f"1-{doc_meta.get('pages', 1)}",
                        effective_date=eff_date,
                        verification_status=doc_meta.get("legal_status"),
                        source_url=url,
                    )
                )
                try:
                    reader = pypdf.PdfReader(str(pdf_path))
                    for pg_idx, page in enumerate(reader.pages, start=1):
                        raw = (page.extract_text() or "").strip()
                        if len(raw) < 40:
                            continue
                        norm = re.sub(r"\s+", " ", raw)
                        chunks.append(
                            RagChunk(
                                chunk_id=f"pdf:{fname}:p{pg_idx}",
                                source_type="gazette_pdf",
                                title=doc_title,
                                text=norm[:2400],
                                notification_number=notif,
                                page_ref=f"{fname} p. {pg_idx}",
                                effective_date=eff_date,
                                verification_status=doc_meta.get("legal_status"),
                                source_url=url,
                            )
                        )
                except Exception as exc:
                    logger.debug("Skipping PDF page parse for %s: %s", fname, exc)
        except Exception as exc:
            logger.warning("Failed indexing sources_manifest.json: %s", exc)

    # 3. Project documentation chunks (README.md & docs/ARCHITECTURE.md)
    repo_root = settings.BASE_DIR.parent
    for doc_name, doc_path in [
        ("NYAYA VISION README.md", repo_root / "README.md"),
        ("NYAYA VISION ARCHITECTURE.md", repo_root / "docs" / "ARCHITECTURE.md"),
    ]:
        if not doc_path.exists():
            continue
        try:
            content = doc_path.read_text(encoding="utf-8")
            sections = re.split(r"\n(?=#{1,3}\s+)", content)
            for idx, sec in enumerate(sections):
                sec_clean = re.sub(r"\s+", " ", sec).strip()
                if len(sec_clean) < 50:
                    continue
                heading = sec.splitlines()[0].lstrip("# ").strip() if sec.splitlines() else doc_name
                chunks.append(
                    RagChunk(
                        chunk_id=f"doc:{doc_path.name}:{idx}",
                        source_type="project_doc",
                        title=f"{doc_name} — {heading[:80]}",
                        text=sec_clean[:2200],
                        page_ref=f"{doc_path.name}",
                    )
                )
        except Exception as exc:
            logger.debug("Failed indexing doc %s: %s", doc_path, exc)

    tokenized = [_tokenize(f"{c.title} {c.rule_number or ''} {c.text}") for c in chunks]
    bm25 = BM25Okapi(tokenized) if tokenized else BM25Okapi([["nyaya", "vision"]])
    return chunks, bm25


def _ensure_index() -> Tuple[List[RagChunk], BM25Okapi]:
    global _CACHED_CHUNKS, _CACHED_BM25
    with _LOCK:
        if _CACHED_CHUNKS is None or _CACHED_BM25 is None:
            _CACHED_CHUNKS, _CACHED_BM25 = _load_static_chunks()
        return _CACHED_CHUNKS, _CACHED_BM25


async def retrieve_grounded_context(
    db: Optional[AsyncIOMotorDatabase],
    query: str,
    rule_ids_hint: Optional[List[str]] = None,
    limit: int = 5,
    allow_hackathon_context: bool = False,
) -> List[SahayakCitation]:
    """Retrieve relevant rules, Gazette excerpts, and project docs grounded in MongoDB + local PDFs."""
    chunks, bm25 = _ensure_index()
    tokens = _tokenize(query)

    # Refresh verification statuses & requirements live from MongoDB legal_rules
    db_rule_map: Dict[str, Dict[str, Any]] = {}
    if db is not None:
        try:
            async for doc in db.legal_rules.find({}, {"_id": 0}):
                if doc.get("rule_id"):
                    db_rule_map[str(doc["rule_id"])] = doc
        except Exception:
            pass

    scored: List[Tuple[float, RagChunk]] = []
    bm25_scores = bm25.get_scores(tokens) if tokens else [0.0] * len(chunks)
    hint_set = set(rule_ids_hint or [])

    for chunk, raw_score in zip(chunks, bm25_scores):
        if chunk.source_type == "project_doc":
            low_chunk = f"{chunk.title} {chunk.text}".lower()
            if any(term in low_chunk for term in ("sih26034", "sih ", "smart india hackathon", "hackwithaditya", "hackathon")):
                continue
        score = float(raw_score)
        if chunk.rule_id and chunk.rule_id in hint_set:
            score += 8.0
        if chunk.source_type == "legal_rule":
            score += 0.35
        if score > 0.25:
            scored.append((score, chunk))

    scored.sort(key=lambda pair: pair[0], reverse=True)

    selected: List[SahayakCitation] = []
    seen_keys: set[str] = set()
    for _, chunk in scored:
        key = chunk.rule_id or chunk.chunk_id
        if key in seen_keys:
            continue
        seen_keys.add(key)

        db_rule = db_rule_map.get(chunk.rule_id or "")
        verification_status = (
            db_rule.get("verification_status")
            if db_rule
            else chunk.verification_status
        )
        effective_date = (
            db_rule.get("effective_from_date")
            if db_rule
            else chunk.effective_date
        )
        page_ref = (
            db_rule.get("source_page_number")
            if db_rule
            else chunk.page_ref
        )
        rule_number = (
            db_rule.get("rule_number_subrule")
            if db_rule
            else chunk.rule_number
        )
        title = (
            db_rule.get("rule_title")
            if db_rule
            else chunk.title
        )
        snippet_text = (
            db_rule.get("legal_requirement")
            if db_rule and db_rule.get("legal_requirement")
            else chunk.text
        )

        selected.append(
            SahayakCitation(
                source_title=str(title),
                rule_id=chunk.rule_id,
                rule_number=rule_number,
                notification_number=chunk.notification_number,
                page_ref=page_ref,
                effective_date=effective_date,
                verification_status=verification_status,
                source_url=chunk.source_url,
                snippet=(snippet_text or "")[:280].strip(),
            )
        )
        if len(selected) >= limit:
            break

    return selected
