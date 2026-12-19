from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.core.datetime_utils import UTCDateTime


class ProductScanHistoryItem(BaseModel):
    scan_id: str
    inspection_id: str
    scanned_at: UTCDateTime
    inspector_email: str
    inspection_status: str
    verified_count: int = 0
    potential_issue_count: int = 0
    unreadable_count: int = 0
    review_required_count: int = 0


class ProductAttachedImage(BaseModel):
    scan_id: str
    image_id: str
    side: str
    original_filename: str


class ProductReportRef(BaseModel):
    inspection_id: str
    scan_id: str
    report_type: str
    generated_at: UTCDateTime
    generated_by: str


class ProductCreate(BaseModel):
    product_name: str = Field(..., min_length=2, max_length=200)
    brand: Optional[str] = Field(default=None, max_length=120)
    category: str = Field(default="biscuits_bakery", max_length=80)
    manufacturer: Optional[str] = Field(default=None, max_length=200)
    is_test_record: bool = False


class ProductUpdate(BaseModel):
    product_name: Optional[str] = Field(default=None, min_length=2, max_length=200)
    brand: Optional[str] = Field(default=None, max_length=120)
    category: Optional[str] = Field(default=None, max_length=80)
    manufacturer: Optional[str] = Field(default=None, max_length=200)


class ProductResponse(BaseModel):
    product_id: str
    product_name: str
    brand: Optional[str] = None
    category: str
    manufacturer: Optional[str] = None
    scan_count: int = 0
    latest_inspection_id: Optional[str] = None
    latest_scan_id: Optional[str] = None
    latest_inspection_status: Optional[str] = None
    latest_summary: Dict[str, Any] = Field(default_factory=dict)
    scan_history: List[ProductScanHistoryItem] = Field(default_factory=list)
    attached_images: List[ProductAttachedImage] = Field(default_factory=list)
    reports: List[ProductReportRef] = Field(default_factory=list)
    provenance: Optional[Dict[str, Any]] = None
    is_test_record: bool = False
    record_classification: str = "REAL"
    created_by: str
    created_at: UTCDateTime
    updated_at: UTCDateTime


class PaginatedProductsResponse(BaseModel):
    items: List[ProductResponse]
    total: int
    page: int
    page_size: int
    total_pages: int
