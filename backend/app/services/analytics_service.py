from collections import Counter, defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Dict, List, Optional

from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.categories import is_food_category
from app.core.datetime_utils import IST_TZ, ensure_utc, ist_now, utc_now
from app.schemas.analytics import (
    BrandDistributionStat,
    CategoryDistributionStat,
    CategoryViolationStat,
    ComplianceTrendPoint,
    DashboardKPIs,
    DashboardOverviewResponse,
    EvidenceAvailabilityStats,
    MissingDeclarationActionItem,
    MissingDeclarationStat,
    ReviewerActivitySummary,
    ReviewerDecisionHistoryEntry,
    ReviewerOverviewKPIs,
    ReviewerOverviewResponse,
    WeeklyActivityBucket,
    WeeklyActivityTotals,
    WeeklyInspectionActivityResponse,
)
from app.schemas.auth import UserPublic, UserRole
from app.services.declaration_service import FIELD_CATALOG
from app.services.inspection_service import _doc_to_list_item


_DECLARATION_APPLICABILITY: Dict[str, tuple[str, str]] = {
    "product_name": ("standard", "Rule 6(1)(b) — Common / Generic Name"),
    "manufacturer_name": ("standard", "Rule 6(1)(a) — Manufacturer / Packer Name"),
    "manufacturer_address": ("standard", "Rule 6(1)(a), Rule 10(1) — Complete Address & PIN"),
    "packer_details": ("conditional_packer", "Rule 6(1)(a) — Applicable when packed separately from manufacturer"),
    "importer_details": ("imported_only", "Rule 6(1)(a) — Imported Packages Only"),
    "import_details": ("imported_only", "Rule 6(1)(aa) — Imported Packages Only"),
    "country_of_origin": ("imported_only", "Rule 6(1)(aa) — Imported Packages Only"),
    "net_quantity": ("standard", "Rule 6(1)(c), Rule 11 — Standard Net Quantity"),
    "mrp": ("standard", "Rule 6(1)(e) — MRP Inclusive of All Taxes"),
    "unit_sale_price": ("conditional_usp", "Rule 6(11) — Applicable unless exempt (RSP == USP)"),
    "mfg_pack_date": ("non_food_std", "Rule 6(1)(d) — Non-Food Std / FSSAI Proviso for Food"),
    "best_before_expiry": ("food_cosmetic_only", "Rule 6(1)(da) — Food / Perishable / Cosmetics Scope"),
    "consumer_care": ("standard", "Rule 6(2) — Consumer Care Name, Address, Phone & Email"),
    "other_declarations": ("optional", "Rule 6(4A) / Category-Specific Declarations"),
}


def _is_declaration_applicable(field_key: str, pctx: Dict[str, Any]) -> tuple[bool, str]:
    scope, note = _DECLARATION_APPLICABILITY.get(field_key, ("optional", "Category-dependent review"))
    is_small = bool(pctx.get("is_small_pack")) and not bool(pctx.get("is_pan_masala"))
    if is_small and field_key not in ("net_quantity", "mrp", "manufacturer_address"):
        return False, "Rule 26(a) — Potential Small-Pack Exemption (<=10g/10ml)"
    if scope == "imported_only":
        if bool(pctx.get("is_imported")) or str(pctx.get("category", "")).lower() == "imported_retail":
            return True, note
        return False, note
    if scope == "food_cosmetic_only":
        if bool(pctx.get("is_food")) or is_food_category(pctx.get("category")) or str(pctx.get("category", "")).lower() == "cosmetics_toiletries":
            return True, note
        return False, note
    if scope in ("conditional_packer", "optional"):
        return False, note
    return True, note


async def get_dashboard_overview(
    db: AsyncIOMotorDatabase,
    date_from: Optional[str] = None,
    date_to: Optional[str] = None,
    category: Optional[str] = None,
    brand: Optional[str] = None,
    actor_user: Optional[UserPublic] = None,
) -> DashboardOverviewResponse:
    """Compute all dashboard KPIs and chart series strictly from real MongoDB documents (excluding TEST records)."""
    import re as _re
    real_filter: Dict[str, Any] = {"is_test_record": {"$ne": True}}
    insp_filter: Dict[str, Any] = {"is_test_record": {"$ne": True}}
    is_inspector_scoped = actor_user is not None and actor_user.role == UserRole.INSPECTOR
    if is_inspector_scoped and actor_user is not None:
        insp_filter["$or"] = [{"created_by": actor_user.email}, {"inspector.email": actor_user.email}]

    if category and category.strip():
        insp_filter["product_context.category"] = category.strip()
    if brand and brand.strip():
        insp_filter["product_context.brand"] = {"$regex": _re.escape(brand.strip()), "$options": "i"}

    if date_from or date_to:
        date_q: Dict[str, Any] = {}
        if date_from:
            date_q["$gte"] = datetime.combine(datetime.fromisoformat(date_from).date(), time.min, tzinfo=IST_TZ).astimezone(timezone.utc)
        if date_to:
            date_q["$lte"] = datetime.combine(datetime.fromisoformat(date_to).date(), time.max, tzinfo=IST_TZ).astimezone(timezone.utc)
        insp_filter["created_at"] = date_q

    docs = (
        await db.inspections.find(insp_filter, {"_id": 0})
        .sort([("created_at", -1), ("inspection_id", -1), ("_id", -1)])
        .to_list(length=10000)
    )
    filtered = bool(date_from or date_to or is_inspector_scoped or (category and category.strip()) or (brand and brand.strip()))
    if filtered:
        product_ids_in_range = {d.get("product_id") or d["scan_id"] for d in docs}
        total_products = len(product_ids_in_range)
    else:
        total_products = await db.products.count_documents(real_filter)
    total_inspections = len(docs) if filtered else await db.inspections.count_documents(real_filter)

    passed_checks = 0
    potential_issues = 0
    potential_issue_checks = 0
    review_required = 0
    not_detected_checks = 0
    not_applicable_checks = 0
    draft_inspections = 0
    submitted_inspections = 0
    in_review_inspections = 0
    approved_inspections = 0
    returned_inspections = 0
    manual_verify_product_keys = set()

    missing_counter: Counter[str] = Counter()
    missing_action_items: List[MissingDeclarationActionItem] = []
    category_counter: Counter[str] = Counter()
    brand_stats_map: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {
            "total_inspections": 0,
            "potential_issues": 0,
            "pending_manual_reviews": 0,
            "approved_inspections": 0,
            "returned_inspections": 0,
        }
    )
    cat_stats_map: Dict[str, Dict[str, int]] = defaultdict(
        lambda: {
            "total_inspections": 0,
            "potential_issues": 0,
            "pending_manual_reviews": 0,
            "approved_inspections": 0,
            "returned_inspections": 0,
        }
    )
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
        ist = str(d.get("inspection_status") or "OPEN").upper()
        if ist in ("OPEN", "DRAFT", "REOPENED"):
            draft_inspections += 1
        elif ist in ("SUBMITTED", "COMPLETED", "IN_REVIEW"):
            submitted_inspections += 1
        if ist == "IN_REVIEW":
            in_review_inspections += 1
        elif ist == "APPROVED":
            approved_inspections += 1
        elif ist == "RETURNED":
            returned_inspections += 1
        if len(d.get("images") or []) > 0:
            scans_with_images += 1
        if d.get("ocr_results"):
            scans_with_ocr += 1
        findings = d.get("evidence_findings") or []
        if len(findings) > 0:
            scans_with_evaluated_evidence += 1
        if len(d.get("generated_reports") or []) > 0:
            scans_with_reports += 1

        pctx = d.get("product_context") or {}
        cat = pctx.get("category") or "uncategorized"
        category_counter[cat] += 1

        created_ist = ensure_utc(d.get("created_at"))
        day_key = (created_ist.astimezone(IST_TZ) if created_ist else ist_now()).strftime("%Y-%m-%d")
        trend_buckets[day_key]["inspections"] += 1

        needs_manual_here = False
        has_potential_issue_here = False

        for f in findings:
            ind = str(f.get("visual_indicator", "")).upper()
            if ind in ("PASS", "VERIFIED"):
                passed_checks += 1
                trend_buckets[day_key]["passed_checks"] += 1
            elif ind == "POTENTIAL_ISSUE":
                potential_issue_checks += 1
                has_potential_issue_here = True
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

        if has_potential_issue_here:
            potential_issues += 1
            trend_buckets[day_key]["potential_issues"] += 1

        # Collect actionable declaration issues: Potential Issues + Missing/Unreadable (deduplicated per scan & field)
        extracted = d.get("extracted_declarations") or {}
        corrected = d.get("corrected_declarations") or {}
        seen_action_keys: set[str] = set()

        for f in findings:
            ind = str(f.get("visual_indicator", "")).upper()
            if ind == "POTENTIAL_ISSUE":
                fk = str(f.get("declaration_key") or f.get("required_declaration") or f.get("rule_id") or "")
                if fk and fk not in corrected and fk not in seen_action_keys:
                    seen_action_keys.add(fk)
                    applicable, app_note = _is_declaration_applicable(fk, pctx)
                    if applicable:
                        missing_action_items.append(
                            MissingDeclarationActionItem(
                                field_key=fk,
                                declaration_name=label_map.get(fk, f.get("rule_title") or fk),
                                product_name=pctx.get("product_name") or d["scan_id"],
                                category=cat,
                                scan_id=d["scan_id"],
                                inspection_id=d.get("inspection_id") or d["scan_id"],
                                evidence_status="POTENTIAL_ISSUE",
                                applicability_note=app_note,
                            )
                        )

        for field_key, decl in extracted.items():
            if field_key in corrected or field_key in seen_action_keys:
                continue
            st = decl.get("status")
            if st in ("NOT_FOUND", "UNREADABLE"):
                missing_counter[field_key] += 1
                needs_manual_here = True
                applicable, app_note = _is_declaration_applicable(field_key, pctx)
                if applicable:
                    seen_action_keys.add(field_key)
                    ev_status = "UNREADABLE" if st == "UNREADABLE" else "NOT_DETECTED"
                    missing_action_items.append(
                        MissingDeclarationActionItem(
                            field_key=field_key,
                            declaration_name=label_map.get(field_key, decl.get("label", field_key)),
                            product_name=pctx.get("product_name") or d["scan_id"],
                            category=cat,
                            scan_id=d["scan_id"],
                            inspection_id=d.get("inspection_id") or d["scan_id"],
                            evidence_status=ev_status,
                            applicability_note=app_note,
                        )
                    )
            elif st in ("NEEDS_MANUAL_REVIEW", "CONFLICT_DETECTED"):
                needs_manual_here = True
                applicable, app_note = _is_declaration_applicable(field_key, pctx)
                if applicable or st == "CONFLICT_DETECTED":
                    seen_action_keys.add(field_key)
                    missing_action_items.append(
                        MissingDeclarationActionItem(
                            field_key=field_key,
                            declaration_name=label_map.get(field_key, decl.get("label", field_key)),
                            product_name=pctx.get("product_name") or d["scan_id"],
                            category=cat,
                            scan_id=d["scan_id"],
                            inspection_id=d.get("inspection_id") or d["scan_id"],
                            evidence_status="CONFLICT_DETECTED" if st == "CONFLICT_DETECTED" else "REVIEW_REQUIRED",
                            applicability_note=app_note,
                        )
                    )

        if d.get("overall_readability_status") == "POOR":
            needs_manual_here = True

        if needs_manual_here:
            manual_verify_product_keys.add(d.get("product_id") or d["scan_id"])
            if d.get("inspection_status") != "APPROVED":
                review_queue_docs.append(d)

        brand_raw = str(pctx.get("brand") or "").strip()
        if not brand_raw:
            m_decl = (extracted.get("manufacturer_name") or {}).get("normalized_value") or (extracted.get("manufacturer_name") or {}).get("extracted_value") or ""
            brand_raw = str(m_decl).strip()[:48] if m_decl else "Unspecified Brand"
        b_row = brand_stats_map[brand_raw]
        c_row = cat_stats_map[cat]
        b_row["total_inspections"] += 1
        c_row["total_inspections"] += 1
        if has_potential_issue_here:
            b_row["potential_issues"] += 1
            c_row["potential_issues"] += 1
        if needs_manual_here and ist != "APPROVED":
            b_row["pending_manual_reviews"] += 1
            c_row["pending_manual_reviews"] += 1
        if ist == "APPROVED":
            b_row["approved_inspections"] += 1
            c_row["approved_inspections"] += 1
        elif ist == "RETURNED":
            b_row["returned_inspections"] += 1
            c_row["returned_inspections"] += 1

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
    brand_stats = [
        BrandDistributionStat(brand=b_name, **vals)
        for b_name, vals in sorted(
            brand_stats_map.items(),
            key=lambda kv: (-kv[1]["total_inspections"], -kv[1]["potential_issues"], kv[0].lower()),
        )[:25]
    ]
    cat_violation_stats = [
        CategoryViolationStat(category=c_name, **vals)
        for c_name, vals in sorted(
            cat_stats_map.items(),
            key=lambda kv: (-kv[1]["total_inspections"], -kv[1]["potential_issues"], kv[0]),
        )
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
            draft_inspections=draft_inspections,
            submitted_inspections=submitted_inspections,
            in_review_inspections=in_review_inspections,
            approved_inspections=approved_inspections,
            returned_inspections=returned_inspections,
            passed_checks=passed_checks,
            potential_issues=potential_issues,
            potential_issue_checks=potential_issue_checks,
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
        missing_declaration_items=missing_action_items[:24],
        product_category_distribution=category_stats,
        brand_distribution=brand_stats,
        category_violation_breakdown=cat_violation_stats,
        compliance_trends=trends,
        weekly_activity=compute_weekly_inspection_activity(docs, weeks=4),
    )


def _parse_dt_utc(val: Any) -> Optional[datetime]:
    return ensure_utc(val)


def _extract_lifecycle_dates(doc: Dict[str, Any]) -> tuple[Optional[date], Optional[date], Optional[date]]:
    """Extract unique per-inspection event dates: (created_date, submitted_date, completed_date).

    Reviewer actions (INSPECTION_APPROVED, INSPECTION_RETURNED) are never counted as
    Inspector created or submitted events.
    """
    history = list(doc.get("review_history") or [])
    created_dt = _parse_dt_utc(doc.get("created_at"))
    if created_dt is None:
        for entry in history:
            if entry.get("action_type") in ("INSPECTION_CREATED", "SCAN_UPLOADED") and str(entry.get("actor_role") or "").lower() != "reviewer":
                created_dt = _parse_dt_utc(entry.get("timestamp"))
                if created_dt is not None:
                    break

    submitted_dt: Optional[datetime] = None
    for entry in history:
        act = str(entry.get("action_type") or "")
        role = str(entry.get("actor_role") or "").lower()
        if act in ("EVIDENCE_EVALUATED", "INSPECTION_SUBMITTED") and role != "reviewer":
            ts = _parse_dt_utc(entry.get("timestamp"))
            if ts is not None and (submitted_dt is None or ts < submitted_dt):
                submitted_dt = ts

    ist = str(doc.get("inspection_status") or "OPEN").upper()
    if submitted_dt is None and ist in ("SUBMITTED", "IN_REVIEW", "COMPLETED") and len(doc.get("evidence_findings") or []) > 0:
        submitted_dt = _parse_dt_utc(doc.get("updated_at")) or created_dt

    completed_dt: Optional[datetime] = None
    if ist not in ("OPEN", "DRAFT", "REOPENED", "RETURNED"):
        for entry in history:
            if str(entry.get("action_type") or "") == "INSPECTION_COMPLETED":
                ts = _parse_dt_utc(entry.get("timestamp"))
                if ts is not None and (completed_dt is None or ts > completed_dt):
                    completed_dt = ts
        if completed_dt is None and ist == "COMPLETED":
            completed_dt = _parse_dt_utc(doc.get("updated_at")) or created_dt

    return (
        created_dt.astimezone(IST_TZ).date() if created_dt else None,
        submitted_dt.astimezone(IST_TZ).date() if submitted_dt else None,
        completed_dt.astimezone(IST_TZ).date() if completed_dt else None,
    )


def compute_weekly_inspection_activity(
    docs: List[Dict[str, Any]],
    weeks: int = 4,
    today_date: Optional[date] = None,
) -> WeeklyInspectionActivityResponse:
    window_weeks = 8 if weeks >= 8 else 4
    today = today_date or ist_now().date()
    current_monday = today - timedelta(days=today.weekday())
    first_monday = current_monday - timedelta(weeks=window_weeks - 1)

    buckets: List[WeeklyActivityBucket] = []
    bucket_ranges: List[tuple[date, date]] = []
    for idx in range(window_weeks):
        w_start = first_monday + timedelta(days=idx * 7)
        w_end_nominal = w_start + timedelta(days=6)
        w_end_display = min(w_end_nominal, today) if idx == window_weeks - 1 else w_end_nominal
        range_lbl = f"{w_start.strftime('%b %d')} – {w_end_display.strftime('%b %d')}"
        buckets.append(
            WeeklyActivityBucket(
                week_index=idx + 1,
                label=f"Week {idx + 1}",
                week_start=w_start.isoformat(),
                week_end=w_end_display.isoformat(),
                range_label=range_lbl,
                created=0,
                submitted=0,
                completed=0,
                has_recorded_history=False,
            )
        )
        bucket_ranges.append((w_start, w_end_nominal))

    earliest_date: Optional[date] = None
    seen_created: set[str] = set()
    seen_submitted: set[str] = set()
    seen_completed: set[str] = set()

    for doc in docs:
        if doc.get("is_test_record") is True:
            continue
        scan_id = str(doc.get("scan_id") or "")
        if not scan_id:
            continue
        c_date, s_date, d_date = _extract_lifecycle_dates(doc)
        for cand in (c_date, s_date, d_date):
            if cand is not None and (earliest_date is None or cand < earliest_date):
                earliest_date = cand

        for idx, (w_start, w_end) in enumerate(bucket_ranges):
            if c_date is not None and scan_id not in seen_created and w_start <= c_date <= w_end:
                buckets[idx].created += 1
                seen_created.add(scan_id)
            if s_date is not None and scan_id not in seen_submitted and w_start <= s_date <= w_end:
                buckets[idx].submitted += 1
                seen_submitted.add(scan_id)
            if d_date is not None and scan_id not in seen_completed and w_start <= d_date <= w_end:
                buckets[idx].completed += 1
                seen_completed.add(scan_id)

    active_weeks = 0
    for idx, (w_start, w_end) in enumerate(bucket_ranges):
        if earliest_date is not None and w_end >= earliest_date:
            buckets[idx].has_recorded_history = True
        if buckets[idx].created > 0 or buckets[idx].submitted > 0 or buckets[idx].completed > 0:
            active_weeks += 1

    recorded_span_weeks = 0
    if earliest_date is not None:
        earliest_monday = earliest_date - timedelta(days=earliest_date.weekday())
        recorded_span_weeks = max(1, ((current_monday - earliest_monday).days // 7) + 1)

    has_sufficient_history = recorded_span_weeks >= window_weeks
    supports_eight_weeks = recorded_span_weeks > 4

    history_notice: Optional[str] = None
    if earliest_date is None:
        history_notice = "No inspections recorded yet. Real activity will populate once scans are created."
    elif not has_sufficient_history:
        history_notice = (
            f"Recorded history begins {earliest_date.isoformat()} ({active_weeks} active week"
            f"{'' if active_weeks == 1 else 's'} in this {window_weeks}-week window; earlier weeks show 0 with no synthetic backfill)."
        )

    totals = WeeklyActivityTotals(
        created=sum(b.created for b in buckets),
        submitted=sum(b.submitted for b in buckets),
        completed=sum(b.completed for b in buckets),
    )

    date_range_label = f"{first_monday.strftime('%b %d')} – {today.strftime('%b %d, %Y')}"
    return WeeklyInspectionActivityResponse(
        window_weeks=window_weeks,
        date_range_label=date_range_label,
        weeks=buckets,
        totals=totals,
        earliest_recorded_date=earliest_date.isoformat() if earliest_date else None,
        active_weeks_with_activity=active_weeks,
        recorded_span_weeks=recorded_span_weeks,
        has_sufficient_history=has_sufficient_history,
        supports_eight_weeks=supports_eight_weeks,
        history_notice=history_notice,
    )


async def get_weekly_inspection_activity(
    db: AsyncIOMotorDatabase,
    weeks: int = 4,
    actor_user: Optional[UserPublic] = None,
) -> WeeklyInspectionActivityResponse:
    insp_filter: Dict[str, Any] = {"is_test_record": {"$ne": True}}
    if actor_user is not None and actor_user.role == UserRole.INSPECTOR:
        insp_filter["$or"] = [{"created_by": actor_user.email}, {"inspector.email": actor_user.email}]
    docs = await db.inspections.find(insp_filter, {"_id": 0}).sort("created_at", -1).to_list(length=2000)
    return compute_weekly_inspection_activity(docs, weeks=weeks)


async def get_reviewer_overview(
    db: AsyncIOMotorDatabase,
    actor_user: UserPublic,
) -> ReviewerOverviewResponse:
    """Compute Reviewer Dashboard metrics, pending queue, and history strictly from MongoDB."""
    actor_email = actor_user.email.strip().lower()
    query: Dict[str, Any] = {"is_test_record": {"$ne": True}}
    if actor_user.role == UserRole.REVIEWER:
        query["$or"] = [
            {"assigned_reviewer_email": actor_email},
            {"assigned_reviewer_email": None},
            {"assigned_reviewer_email": {"$exists": False}},
            {"assigned_reviewer_email": ""},
        ]

    docs = await db.inspections.find(query, {"_id": 0}).sort("updated_at", -1).to_list(length=1000)

    assigned_to_me = 0
    pending_review = 0
    in_progress = 0
    returned_for_correction = 0
    approved_by_me = 0

    pending_docs: List[tuple[int, Dict[str, Any]]] = []
    decision_entries: List[ReviewerDecisionHistoryEntry] = []
    findings_verified = 0
    notes_logged = 0
    approvals_recorded = 0
    returns_recorded = 0

    for d in docs:
        ist = str(d.get("inspection_status") or "OPEN").upper()
        assigned_rev = str(d.get("assigned_reviewer_email") or "").strip().lower()
        is_assigned_me = assigned_rev == actor_email
        if is_assigned_me:
            assigned_to_me += 1

        if ist in ("IN_REVIEW", "SUBMITTED"):
            pending_review += 1
            pending_docs.append((0 if is_assigned_me else 1, d))
        elif ist == "REOPENED":
            pending_review += 1
            pending_docs.append((0 if is_assigned_me else 1, d))

        if is_assigned_me and ist in ("IN_REVIEW", "SUBMITTED", "REOPENED"):
            in_progress += 1

        if ist == "RETURNED":
            ret_by = str(d.get("last_decision_by") or "").strip().lower()
            if is_assigned_me or ret_by == actor_email or not assigned_rev:
                returned_for_correction += 1

        pctx = d.get("product_context") or {}
        insp = d.get("inspector") or {}
        insp_email = str(insp.get("email") or d.get("created_by") or "")
        insp_name = insp.get("full_name")

        for note in d.get("inspection_notes") or []:
            if str(note.get("author_email") or "").strip().lower() == actor_email:
                notes_logged += 1

        approved_this_by_me = False
        for h in d.get("review_history") or []:
            h_actor = str(h.get("actor_email") or "").strip().lower()
            if h_actor != actor_email:
                continue
            atype = h.get("action_type")
            if atype == "FINDING_STATUS_UPDATED":
                findings_verified += 1
            elif atype in ("INSPECTION_APPROVED", "INSPECTION_RETURNED"):
                decision = "APPROVED" if atype == "INSPECTION_APPROVED" else "RETURNED"
                if decision == "APPROVED":
                    approvals_recorded += 1
                    approved_this_by_me = True
                else:
                    returns_recorded += 1
                ts = ensure_utc(h.get("timestamp") or d.get("updated_at") or d.get("created_at")) or utc_now()
                reason_txt = str((h.get("details") or {}).get("reason") or h.get("summary") or "")
                decision_entries.append(
                    ReviewerDecisionHistoryEntry(
                        scan_id=d["scan_id"],
                        inspection_id=d.get("inspection_id") or d["scan_id"],
                        product_name=pctx.get("product_name") or d["scan_id"],
                        category=pctx.get("category") or "uncategorized",
                        inspector_email=insp_email,
                        inspector_name=insp_name,
                        decision=decision,
                        decision_date=ts,
                        comments=reason_txt,
                        batch_id=d.get("batch_id"),
                        batch_position=d.get("batch_position"),
                    )
                )

        if ist == "APPROVED" and (
            approved_this_by_me or str(d.get("last_decision_by") or "").strip().lower() == actor_email
        ):
            approved_by_me += 1

    pending_docs.sort(
        key=lambda pair: (
            (ensure_utc(pair[1].get("submitted_at") or pair[1].get("created_at")) or utc_now()).timestamp(),
            str(pair[1].get("inspection_id") or pair[1]["scan_id"]),
        ),
        reverse=True,
    )
    decision_entries.sort(key=lambda e: (ensure_utc(e.decision_date) or utc_now()).timestamp(), reverse=True)

    return ReviewerOverviewResponse(
        kpis=ReviewerOverviewKPIs(
            assigned_to_me=assigned_to_me,
            pending_review=pending_review,
            in_progress=in_progress,
            returned_for_correction=returned_for_correction,
            approved_by_me=approved_by_me,
        ),
        my_pending_reviews=[_doc_to_list_item(item) for _, item in pending_docs[:12]],
        recently_reviewed=decision_entries[:12],
        activity_summary=ReviewerActivitySummary(
            total_decisions_recorded=approvals_recorded + returns_recorded,
            approvals_recorded=approvals_recorded,
            returns_recorded=returns_recorded,
            findings_verified=findings_verified,
            notes_logged=notes_logged,
        ),
    )
