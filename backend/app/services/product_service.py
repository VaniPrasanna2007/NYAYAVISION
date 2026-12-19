from datetime import datetime, timezone
import math
import re
from typing import Any, Dict, List, Optional
import uuid

from fastapi import HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.categories import is_active_food_category, normalize_active_food_category

from app.schemas.product import (
    PaginatedProductsResponse,
    ProductAttachedImage,
    ProductCreate,
    ProductReportRef,
    ProductResponse,
    ProductScanHistoryItem,
    ProductUpdate,
)


def _new_product_id() -> str:
    now = datetime.now(timezone.utc)
    return f"PRD-{now.strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"


async def find_or_create_product_for_scan(
    db: AsyncIOMotorDatabase,
    product_name: str,
    brand: Optional[str],
    category: str,
    actor_email: str,
    explicit_product_id: Optional[str] = None,
    is_test_record: bool = False,
) -> str:
    now = datetime.now(timezone.utc)
    if explicit_product_id:
        doc = await db.products.find_one({"product_id": explicit_product_id})
        if not doc:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Product '{explicit_product_id}' not found in repository",
            )
        return doc["product_id"]

    query: Dict[str, Any] = {
        "product_name": {"$regex": f"^{re.escape(product_name.strip())}$", "$options": "i"},
        "category": category,
        "is_test_record": {"$eq": True} if is_test_record else {"$ne": True},
    }
    if brand:
        query["brand"] = {"$regex": f"^{re.escape(brand.strip())}$", "$options": "i"}
    else:
        query["$or"] = [{"brand": None}, {"brand": ""}]

    existing = await db.products.find_one(query)
    if existing:
        return existing["product_id"]

    product_id = _new_product_id()
    doc = {
        "product_id": product_id,
        "product_name": product_name.strip(),
        "brand": brand.strip() if brand else None,
        "category": category,
        "manufacturer": None,
        "scan_count": 0,
        "latest_inspection_id": None,
        "latest_scan_id": None,
        "latest_inspection_status": None,
        "latest_summary": {},
        "scan_history": [],
        "attached_images": [],
        "reports": [],
        "is_test_record": is_test_record,
        "record_classification": "TEST" if is_test_record else "REAL",
        "manually_registered": False,
        "created_by": actor_email,
        "created_at": now,
        "updated_at": now,
    }
    await db.products.insert_one(doc)
    return product_id


async def sync_product_with_inspection(db: AsyncIOMotorDatabase, scan_id: str) -> None:
    """Keep the Product Repository record synchronized with the latest scan, images, OCR manufacturer & findings."""
    insp = await db.inspections.find_one({"scan_id": scan_id}, {"_id": 0})
    if not insp or not insp.get("product_id"):
        return

    product_id = insp["product_id"]
    prod = await db.products.find_one({"product_id": product_id}, {"_id": 0})
    if not prod:
        return

    now = datetime.now(timezone.utc)
    findings = insp.get("evidence_findings") or []
    summary = {
        "total_findings": len(findings),
        "verified_count": sum(1 for f in findings if str(f.get("visual_indicator", "")).upper() in ("PASS", "VERIFIED")),
        "potential_issue_count": sum(1 for f in findings if f["visual_indicator"] == "POTENTIAL_ISSUE"),
        "unreadable_count": 0,
        "review_required_count": sum(1 for f in findings if str(f.get("visual_indicator", "")).upper() in ("REVIEW_REQUIRED", "UNREADABLE")),
        "not_detected_count": sum(1 for f in findings if f.get("visual_indicator") == "NOT_DETECTED"),
        "not_applicable_count": sum(1 for f in findings if f.get("visual_indicator") == "NOT_APPLICABLE"),
    }

    # Resolve manufacturer from corrected_declarations or extracted_declarations
    corr = insp.get("corrected_declarations") or {}
    ext = insp.get("extracted_declarations") or {}
    mfg = prod.get("manufacturer")
    if "manufacturer_name" in corr:
        mfg = corr["manufacturer_name"].get("corrected_value") or mfg
    elif (ext.get("manufacturer_name") or {}).get("extracted_value"):
        mfg = ext["manufacturer_name"]["extracted_value"]

    hist_item = ProductScanHistoryItem(
        scan_id=insp["scan_id"],
        inspection_id=insp.get("inspection_id") or insp["scan_id"],
        scanned_at=insp["created_at"],
        inspector_email=insp["created_by"],
        inspection_status=insp.get("inspection_status", "OPEN"),
        verified_count=summary["verified_count"],
        potential_issue_count=summary["potential_issue_count"],
        unreadable_count=summary["unreadable_count"],
        review_required_count=summary["review_required_count"],
    ).model_dump(mode="json")

    scan_history = [h for h in prod.get("scan_history", []) if h["scan_id"] != scan_id]
    scan_history.insert(0, hist_item)

    existing_imgs = [im for im in prod.get("attached_images", []) if im["scan_id"] != scan_id]
    new_imgs = [
        ProductAttachedImage(
            scan_id=scan_id,
            image_id=im["image_id"],
            side=im["side"],
            original_filename=im["original_filename"],
        ).model_dump(mode="json")
        for im in insp.get("images", [])
    ]

    existing_reports = [r for r in prod.get("reports", []) if r.get("scan_id") != scan_id]
    new_reports = [
        ProductReportRef(
            inspection_id=rep.get("inspection_id") or insp.get("inspection_id") or scan_id,
            scan_id=scan_id,
            report_type=f"PDF+DOCX v{rep.get('version', 1)} ({rep.get('preliminary_status', 'Preliminary')})",
            generated_at=rep.get("generated_at") or now,
            generated_by=rep.get("generated_by") or insp.get("created_by") or "system",
        ).model_dump(mode="json")
        for rep in (insp.get("generated_reports") or [])
    ]

    await db.products.update_one(
        {"product_id": product_id},
        {
            "$set": {
                "manufacturer": mfg,
                "scan_count": len(scan_history),
                "latest_inspection_id": insp.get("inspection_id") or insp["scan_id"],
                "latest_scan_id": scan_id,
                "latest_inspection_status": insp.get("inspection_status", "OPEN"),
                "latest_summary": summary,
                "scan_history": scan_history,
                "attached_images": new_imgs + existing_imgs,
                "reports": new_reports + existing_reports,
                "provenance": insp.get("provenance") or prod.get("provenance"),
                "updated_at": now,
            }
        },
    )


async def create_product(db: AsyncIOMotorDatabase, payload: ProductCreate, actor_email: str) -> ProductResponse:
    now = datetime.now(timezone.utc)
    product_id = _new_product_id()
    normalized_cat = normalize_active_food_category(payload.category)
    doc = {
        "product_id": product_id,
        "product_name": payload.product_name.strip(),
        "brand": payload.brand.strip() if payload.brand else None,
        "category": normalized_cat,
        "manufacturer": payload.manufacturer.strip() if payload.manufacturer else None,
        "scan_count": 0,
        "latest_inspection_id": None,
        "latest_scan_id": None,
        "latest_inspection_status": None,
        "latest_summary": {},
        "scan_history": [],
        "attached_images": [],
        "reports": [],
        "is_test_record": payload.is_test_record,
        "record_classification": "TEST" if payload.is_test_record else "REAL",
        "manually_registered": True,
        "created_by": actor_email,
        "created_at": now,
        "updated_at": now,
    }
    await db.products.insert_one(dict(doc))
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "PRODUCT_CREATED",
        "resource_type": "product",
        "resource_id": product_id,
        "details": {"product_name": doc["product_name"]},
        "timestamp": now,
    })
    return ProductResponse(**doc)


async def list_products(
    db: AsyncIOMotorDatabase,
    search: Optional[str] = None,
    category: Optional[str] = None,
    page: int = 1,
    page_size: int = 10,
    include_test: bool = False,
) -> PaginatedProductsResponse:
    query: Dict[str, Any] = {}
    if not include_test:
        query["is_test_record"] = {"$ne": True}
    if category:
        query["category"] = category
    if search:
        query["$or"] = [
            {"product_id": {"$regex": search, "$options": "i"}},
            {"product_name": {"$regex": search, "$options": "i"}},
            {"brand": {"$regex": search, "$options": "i"}},
            {"manufacturer": {"$regex": search, "$options": "i"}},
        ]

    total = await db.products.count_documents(query)
    total_pages = max(1, math.ceil(total / page_size))
    skip = (page - 1) * page_size
    docs = (
        await db.products.find(query, {"_id": 0})
        .sort("updated_at", -1)
        .skip(skip)
        .limit(page_size)
        .to_list(length=page_size)
    )
    return PaginatedProductsResponse(
        items=[ProductResponse(**d) for d in docs],
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def get_product(db: AsyncIOMotorDatabase, product_id: str) -> ProductResponse:
    doc = await db.products.find_one({"product_id": product_id}, {"_id": 0})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Product '{product_id}' not found")
    return ProductResponse(**doc)


async def update_product(
    db: AsyncIOMotorDatabase,
    product_id: str,
    payload: ProductUpdate,
    actor_email: str,
) -> ProductResponse:
    existing = await db.products.find_one({"product_id": product_id}, {"_id": 0})
    if not existing:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Product '{product_id}' not found")
    updates = payload.model_dump(exclude_unset=True)
    if not updates:
        return ProductResponse(**existing)
    if "category" in updates and updates["category"] is not None:
        req_cat = str(updates["category"]).strip()
        existing_cat = str(existing.get("category") or "").strip().lower()
        if req_cat.lower() == existing_cat and not is_active_food_category(req_cat):
            updates["category"] = existing_cat
        else:
            updates["category"] = normalize_active_food_category(req_cat)
    updates["updated_at"] = datetime.now(timezone.utc)
    await db.products.update_one({"product_id": product_id}, {"$set": updates})
    updated = await db.products.find_one({"product_id": product_id}, {"_id": 0})
    await db.audit_logs.insert_one({
        "actor_email": actor_email,
        "action": "PRODUCT_UPDATED",
        "resource_type": "product",
        "resource_id": product_id,
        "details": {"fields": list(updates.keys())},
        "timestamp": updates["updated_at"],
    })
    return ProductResponse(**updated)  # type: ignore[arg-type]
