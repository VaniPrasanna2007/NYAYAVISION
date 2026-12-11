from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from app.schemas.rule import SourceReference


class ComplianceStatus(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARNING = "WARNING"
    NOT_APPLICABLE = "NOT_APPLICABLE"
    MANUAL_LEGAL_REVIEW = "MANUAL_LEGAL_REVIEW"


class ComplianceFinding(BaseModel):
    """Every finding binds directly to the frozen rule version and official source reference."""

    rule_id: str
    rule_version: int
    status: ComplianceStatus
    message: str
    observed_value: Optional[str] = None
    source_reference: SourceReference
    evidence_bbox: Optional[List[int]] = None
    evidence_image_id: Optional[str] = None


class InspectionRuleBinding(BaseModel):
    """Stored on each inspection so historical scans always retain exact rule versions."""

    inspection_id: str
    rule_set_snapshot_id: str
    evaluated_at: datetime
    findings: List[ComplianceFinding] = Field(default_factory=list)
    meta: Dict[str, Any] = Field(default_factory=dict)
