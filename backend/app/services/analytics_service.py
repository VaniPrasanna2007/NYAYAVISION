from collections import Counter, defaultdict
from datetime import datetime, time, timezone
from typing import Any, Dict, List, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.schemas.analytics import (
    CategoryDistributionStat,
    ComplianceTrendPoint,
    DashboardKPIs,
    DashboardOverviewResponse,
    EvidenceAvailabilityStats,
    MissingDeclarationStat,
)
from app.services.declaration_service import FIELD_CATALOG
from app.services.inspection_service import _doc_to_list_item


async def get_dashboard_overview(
    db: AsyncIOMotorDatabase,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
) -> DashboardOverviewResponse:
    """Compute all dashboard KPIs and chart series strictly from real MongoDB documents (excluding TEST records)."""
    real_filter: Dict[str, Any] = {"is_test_record": {"$ne": True}}
    insp_filter: Dict[str, Any] = {"is_test_record": {"$ne": True}}
    if date_from or date_to:
        date_q: Dict[str, Any] = {}
        if date_from:
            date_q["$gte"] = datetime.combine(datetime.fromisoformat(date_from).date(), time.min, tzinfo=timezone.utc)
        if date_to:
            date_q["$lte"] = datetime.combine(datetime.fromisoformat(date_to).date(), time.max, tzinfo=timezone.utc)
        insp_filter["created_at"] = date_q

    docs = await db.inspections.find(insp_filter, {"_id": 0}).sort("created_at", -1).to_list(length=1000)
    if date_from or date_to:
        product_ids_in_range = {d.get("product_id") or d["scan_id"] for d in docs}
        total_products = len(product_ids_in_range)
    else:
        total_products = await db.products.count_documents(real_filter)
    total_inspections = len(docs) if (date_from or date_to) else await db.inspections.count_documents(real_filter)

    passed_checks = 0
    potential_issues = 0
    review_required = 0
    not_detected_checks = 0
    not_applicable_checks = 0
    manual_verify_product_keys = set()

    missing_counter: Counter[str] = Counter()
    category_counter: Counter[str] = Counter()
    trend_buckets: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {
            "inspections": 0,
            "passed_checks": 0,
            "potential_issues": 0,
            "review_required": 0,
            "not_detected_checks": 0,
            "not_applicable_checks": 0,
        }
    )

    label_map = dict(FIELD_CATALOG)

    scans_with_images = 0
    scans_with_ocr = 0
    scans_with_evaluated_evidence = 0
    scans_with_reports = 0
    review_queue_docs: List[Dict[str, Any]] = []

    for d in docs:
        if len(d.get("images") or []) > 0:
            scans_with_images += 1
        if d.get("ocr_results"):
            scans_with_ocr += 1
        findings = d.get("evidence_findings") or []
        if len(findings) > 0:
            scans_with_evaluated_evidence += 1
        if len(d.get("generated_reports") or []) > 0:
            scans_with_reports += 1

        cat = (d.get("product_context") or {}).get("category") or "uncategorized"
        category_counter[cat] += 1

        day_key = d["created_at"].strftime("%Y-%m-%d")
        trend_buckets[day_key]["inspections"] += 1

        needs_manual_here = False

        for f in findings:
            ind = str(f.get("visual_indicator", "")).upper()
            if ind in ("PASS", "VERIFIED"):
                passed_checks += 1
                trend_buckets[day_key]["passed_checks"] += 1
            elif ind == "POTENTIAL_ISSUE":
                potential_issues += 1
                trend_buckets[day_key]["potential_issues"] += 1
            elif ind in ("REVIEW_REQUIRED", "UNREADABLE"):
                review_required += 1
                trend_buckets[day_key]["review_required"] += 1
                needs_manual_here = True
            elif ind == "NOT_DETECTED":
                not_detected_checks += 1
                trend_buckets[day_key]["not_detected_checks"] += 1
                needs_manual_here = True
            elif ind == "NOT_APPLICABLE":
                not_applicable_checks += 1
                trend_buckets[day_key]["not_applicable_checks"] += 1

        # Count missing / unreadable declarations (excluding fields already manually corrected)
        extracted = d.get("extracted_declarations") or {}
        corrected = d.get("corrected_declarations") or {}
        for field_key, decl in extracted.items():
            if field_key in corrected:
                continue
            st = decl.get("status")
            if st in ("NOT_FOUND", "UNREADABLE"):
                missing_counter[field_key] += 1
                needs_manual_here = True
            elif st in ("NEEDS_MANUAL_REVIEW", "CONFLICT_DETECTED"):
                needs_manual_here = True

        if d.get("overall_readability_status") == "POOR":
            needs_manual_here = True

        if needs_manual_here:
            manual_verify_product_keys.add(d.get("product_id") or d["scan_id"])
            if d.get("inspection_status") != "APPROVED":
                review_queue_docs.append(d)

    recent = [_doc_to_list_item(d) for d in docs[:8]]
    manual_review_queue = [_doc_to_list_item(d) for d in review_queue_docs[:8]]

    missing_stats = [
        MissingDeclarationStat(field_key=fk, label=label_map.get(fk, fk), count=cnt)
        for fk, cnt in missing_counter.most_common(8)
    ]

    category_stats = [
        CategoryDistributionStat(category=cat, count=cnt)
        for cat, cnt in category_counter.most_common()
    ]

    trends = [
        ComplianceTrendPoint(
            date=day,
            inspections=vals["inspections"],
            passed_checks=vals["passed_checks"],
            potential_issues=vals["potential_issues"],
            review_required=vals["review_required"],
            not_detected_checks=vals["not_detected_checks"],
            not_applicable_checks=vals["not_applicable_checks"],
        )
        for day, vals in sorted(trend_buckets.items())
    ]

    return DashboardOverviewResponse(
        kpis=DashboardKPIs(
            total_products_scanned=total_products,
            total_inspections=total_inspections,
            passed_checks=passed_checks,
            potential_issues=potential_issues,
            review_required=review_required,
            not_detected_checks=not_detected_checks,
            not_applicable_checks=not_applicable_checks,
            products_requiring_manual_verification=len(manual_verify_product_keys),
        ),
        recent_inspections=recent,
        manual_review_queue=manual_review_queue,
        evidence_availability=EvidenceAvailabilityStats(
            scans_with_images=scans_with_images,
            scans_with_ocr=scans_with_ocr,
            scans_with_evaluated_evidence=scans_with_evaluated_evidence,
            scans_with_reports=scans_with_reports,
        ),
        most_common_missing_declarations=missing_stats,
        product_category_distribution=category_stats,
        compliance_trends=trends,
    )
