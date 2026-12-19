from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.core.datetime_utils import UTCDateTime


class VerificationStatus(str, Enum):
    PENDING_LEGAL_REVIEW = "PENDING_LEGAL_REVIEW"
    LEGALLY_VERIFIED = "LEGALLY_VERIFIED"
    SUPERSEDED = "SUPERSEDED"
    NOT_YET_EFFECTIVE = "NOT_YET_EFFECTIVE"
    MANUAL_LEGAL_REVIEW = "MANUAL_LEGAL_REVIEW"


class RequirementType(str, Enum):
    STATUTORY = "STATUTORY"
    OPTIONAL_PERMISSIBLE = "OPTIONAL_PERMISSIBLE"
    EXEMPTION_SCOPE = "EXEMPTION_SCOPE"


class AmendmentHistoryItem(BaseModel):
    notification_number: str
    publication_date: str
    effective_date: str
    source_document_name: str
    source_page_number: str
    summary: str


class ValidationCondition(BaseModel):
    mode: str
    statutory: bool
    logic: str


class SourceReference(BaseModel):
    """Embedded in every compliance finding so legal provenance is always traceable."""

    rule_id: str
    rule_version: int
    rule_set_snapshot_id: str
    rule_number_subrule: str
    rule_title: str
    requirement_type: RequirementType
    notification_number: Optional[str] = None
    publication_date: Optional[str] = None
    effective_from_date: str
    effective_until_date: Optional[str] = None
    official_source_url: str
    source_document_name: str
    source_page_number: str
    verification_status: VerificationStatus


class LegalRuleBase(BaseModel):
    rule_id: str = Field(..., min_length=3, max_length=64)
    rule_number_subrule: str = Field(..., min_length=2)
    rule_title: str = Field(..., min_length=3)
    requirement_type: RequirementType = RequirementType.STATUTORY
    legal_requirement: str = Field(..., min_length=10)
    applicable_product_category: List[str] = Field(default_factory=list)
    excluded_categories: List[str] = Field(default_factory=list)
    required_declaration: str
    validation_condition: ValidationCondition
    effective_from_date: str = Field(..., pattern=r"^\d{4}-\d{2}-\d{2}$")
    effective_until_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    official_source_url: str
    source_document_name: str
    source_page_number: str
    notification_number: Optional[str] = None
    publication_date: Optional[str] = None
    verification_status: VerificationStatus = VerificationStatus.PENDING_LEGAL_REVIEW
    is_active: bool = True
    amendment_history: List[AmendmentHistoryItem] = Field(default_factory=list)


class LegalRuleCreate(LegalRuleBase):
    change_reason: str = Field(default="Initial rule registration", min_length=3)


class LegalRuleUpdate(BaseModel):
    rule_number_subrule: Optional[str] = None
    rule_title: Optional[str] = None
    requirement_type: Optional[RequirementType] = None
    legal_requirement: Optional[str] = None
    applicable_product_category: Optional[List[str]] = None
    excluded_categories: Optional[List[str]] = None
    required_declaration: Optional[str] = None
    validation_condition: Optional[ValidationCondition] = None
    effective_from_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    effective_until_date: Optional[str] = Field(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    official_source_url: Optional[str] = None
    source_document_name: Optional[str] = None
    source_page_number: Optional[str] = None
    notification_number: Optional[str] = None
    publication_date: Optional[str] = None
    verification_status: Optional[VerificationStatus] = None
    is_active: Optional[bool] = None
    amendment_history: Optional[List[AmendmentHistoryItem]] = None
    change_reason: str = Field(..., min_length=3)


class LegalRuleResponse(LegalRuleBase):
    version: int
    currently_effective: bool
    updated_at: UTCDateTime
    updated_by: str


class RuleVersionRecord(BaseModel):
    rule_id: str
    version: int
    rule_snapshot: Dict[str, Any]
    change_reason: str
    changed_by: str
    changed_at: UTCDateTime


class RuleSetSnapshotSummary(BaseModel):
    snapshot_id: str
    created_at: UTCDateTime
    created_by: str
    reason: str
    rule_count: int
    rule_versions: Dict[str, int]


class SourceDocumentResponse(BaseModel):
    local_filename: str
    file_size_bytes: int
    sha256: str
    official_source_url: str
    document_title: str
    notification_number: str
    publication_date: str
    effective_date: str
    legal_status: str
    pages: int
