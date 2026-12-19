from typing import Any, Dict, List, Literal, Optional
from pydantic import BaseModel, Field

from app.core.datetime_utils import UTCDateTime


AssistantLanguage = Literal["te", "en", "hi"]
ChatMessageRole = Literal["user", "assistant"]
FindingConsumerStatus = Literal[
    "Appears Correct",
    "Potential Issue",
    "Not Detected",
    "Unreadable",
    "Evidence Insufficient",
    "Not Applicable",
]


class SahayakCitation(BaseModel):
    source_title: str
    rule_id: Optional[str] = None
    rule_number: Optional[str] = None
    notification_number: Optional[str] = None
    page_ref: Optional[str] = None
    effective_date: Optional[str] = None
    verification_status: Optional[str] = None
    source_url: Optional[str] = None
    snippet: Optional[str] = None


class SahayakDeclarationFinding(BaseModel):
    field_key: str
    field_label: str
    detected_value: Optional[str] = None
    status: FindingConsumerStatus
    rule_reference: Optional[str] = None
    verification_status: Optional[str] = None
    explanation: str
    side: Optional[str] = None
    confidence: Optional[float] = None


class SahayakProductAnalysisSummary(BaseModel):
    product_name: Optional[str] = None
    category: str = "biscuits_bakery"
    uploaded_sides: List[str] = Field(default_factory=list)
    missing_recommended_sides: List[str] = Field(default_factory=list)
    needs_more_images: bool = False
    follow_up_image_prompt: Optional[str] = None
    overall_summary: str
    recommended_guidance: Optional[str] = None
    quality_warnings: List[str] = Field(default_factory=list)
    conflicts: List[str] = Field(default_factory=list)
    findings: List[SahayakDeclarationFinding] = Field(default_factory=list)


class SahayakAttachment(BaseModel):
    image_id: str
    side: Literal["front", "back", "side"]
    filename: str
    url: str
    quality_status: str
    blur_score: float = 0.0
    brightness: float = 0.0
    contrast: float = 0.0
    warnings: List[str] = Field(default_factory=list)


class SahayakMessage(BaseModel):
    message_id: str
    client_request_id: Optional[str] = None
    role: ChatMessageRole
    content: str
    language: AssistantLanguage = "en"
    detected_input_language: Optional[AssistantLanguage] = None
    created_at: UTCDateTime
    citations: List[SahayakCitation] = Field(default_factory=list)
    attachments: List[SahayakAttachment] = Field(default_factory=list)
    product_analysis: Optional[SahayakProductAnalysisSummary] = None
    is_out_of_domain: bool = False
    generation_mode: Literal["cloud_llm", "local_fallback"] = "local_fallback"
    generation_latency_ms: Optional[float] = None


class SahayakConversationSummary(BaseModel):
    chat_id: str
    title: str
    language: AssistantLanguage = "en"
    message_count: int = 0
    has_images: bool = False
    last_message_preview: str = ""
    created_at: UTCDateTime
    updated_at: UTCDateTime


class SahayakConversationDetail(BaseModel):
    chat_id: str
    title: str
    language: AssistantLanguage = "en"
    messages: List[SahayakMessage] = Field(default_factory=list)
    active_attachments: List[SahayakAttachment] = Field(default_factory=list)
    latest_product_analysis: Optional[SahayakProductAnalysisSummary] = None
    context_meta: Dict[str, Any] = Field(default_factory=dict)
    created_at: UTCDateTime
    updated_at: UTCDateTime


class SahayakCreateChatRequest(BaseModel):
    title: Optional[str] = Field(default=None, max_length=120)
    language: Optional[AssistantLanguage] = None


class SahayakRenameChatRequest(BaseModel):
    title: str = Field(..., min_length=1, max_length=120)


class SahayakChatTurnRequest(BaseModel):
    message: str = Field(default="", max_length=4000)
    language: Optional[AssistantLanguage] = None
    input_mode: Literal["text", "voice"] = "text"
    client_request_id: Optional[str] = Field(default=None, max_length=80)


class SahayakTTSRequest(BaseModel):
    text: str = Field(..., min_length=1, max_length=5000)
    language: AssistantLanguage = "en"
