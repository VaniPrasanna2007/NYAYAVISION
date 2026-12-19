import json
import re
from typing import List, Optional, Tuple

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from fastapi.responses import FileResponse, StreamingResponse
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.api.deps import get_current_user, require_roles
from app.core.database import get_database
from app.schemas.auth import UserPublic, UserRole
from app.schemas.sahayak import (
    AssistantLanguage,
    SahayakChatTurnRequest,
    SahayakConversationDetail,
    SahayakConversationSummary,
    SahayakCreateChatRequest,
    SahayakMessage,
    SahayakRenameChatRequest,
    SahayakTTSRequest,
)
from app.services import sahayak_chat_service, sahayak_tts_service, sahayak_vision_service

router = APIRouter(prefix="/sahayak", tags=["NYAYA SAHAYAK Assistant"])


def _normalize_lang(lang: Optional[str], user: UserPublic) -> Optional[AssistantLanguage]:
    if lang in {"te", "en", "hi"}:
        return lang  # type: ignore[return-value]
    return None


@router.get("/conversations", response_model=List[SahayakConversationSummary])
async def list_conversations(
    search: Optional[str] = Query(default=None),
    current_user: UserPublic = Depends(require_roles([UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> List[SahayakConversationSummary]:
    return await sahayak_chat_service.list_conversations(
        db, user_email=current_user.email, search=search
    )


@router.post("/conversations", response_model=SahayakConversationDetail, status_code=status.HTTP_201_CREATED)
async def create_conversation(
    payload: SahayakCreateChatRequest = SahayakCreateChatRequest(),
    current_user: UserPublic = Depends(require_roles([UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> SahayakConversationDetail:
    lang = _normalize_lang(payload.language, current_user) or "en"
    return await sahayak_chat_service.create_conversation(
        db=db,
        user_email=current_user.email,
        title=payload.title,
        language=lang,
    )


@router.get("/conversations/{chat_id}", response_model=SahayakConversationDetail)
async def get_conversation(
    chat_id: str,
    current_user: UserPublic = Depends(require_roles([UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> SahayakConversationDetail:
    return await sahayak_chat_service.get_conversation(db, chat_id=chat_id, user_email=current_user.email)


@router.patch("/conversations/{chat_id}", response_model=SahayakConversationDetail)
async def rename_conversation(
    chat_id: str,
    payload: SahayakRenameChatRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> SahayakConversationDetail:
    return await sahayak_chat_service.rename_conversation(
        db=db, chat_id=chat_id, user_email=current_user.email, title=payload.title
    )


@router.delete("/conversations/{chat_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_conversation(
    chat_id: str,
    current_user: UserPublic = Depends(require_roles([UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> Response:
    await sahayak_chat_service.delete_conversation(db, chat_id=chat_id, user_email=current_user.email)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/conversations/{chat_id}/images/{image_id}", response_model=SahayakConversationDetail)
async def remove_conversation_image(
    chat_id: str,
    image_id: str,
    current_user: UserPublic = Depends(require_roles([UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> SahayakConversationDetail:
    return await sahayak_chat_service.remove_chat_image(
        db=db,
        chat_id=chat_id,
        user_email=current_user.email,
        image_id=image_id,
    )


@router.get("/conversations/{chat_id}/images/{image_id}")
async def get_conversation_image(
    chat_id: str,
    image_id: str,
    current_user: UserPublic = Depends(require_roles([UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> FileResponse:
    doc = await sahayak_chat_service._get_owned_chat_doc(db, chat_id=chat_id, user_email=current_user.email)
    imgs = (doc.get("context") or {}).get("uploaded_images") or []
    match = next((m for m in imgs if m.get("image_id") == image_id), None)
    if not match:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Uploaded chat image not found")
    target = sahayak_vision_service.resolve_sahayak_image_path(
        user_email=current_user.email,
        chat_id=chat_id,
        rel_path=match["raw_rel_path"],
    )
    return FileResponse(path=target, media_type=match.get("mime_type", "image/jpeg"))


class SahayakTurnResponse(SahayakConversationDetail):
    latest_user_message: SahayakMessage
    latest_assistant_message: SahayakMessage


@router.post("/conversations/{chat_id}/messages", response_model=SahayakTurnResponse)
async def post_message(
    chat_id: str,
    message: str = Form(default=""),
    language: Optional[str] = Form(default=None),
    sides_json: str = Form(default="[]"),
    product_name_hint: Optional[str] = Form(default=None),
    client_request_id: Optional[str] = Form(default=None),
    files: List[UploadFile] = File(default=[]),
    current_user: UserPublic = Depends(require_roles([UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> SahayakTurnResponse:
    if not (message or "").strip() and not files:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enter a question, speak a message, or upload a product image.",
        )

    try:
        parsed_sides = json.loads(sides_json or "[]")
        if not isinstance(parsed_sides, list):
            parsed_sides = []
    except Exception:
        parsed_sides = []

    uploads: List[Tuple[UploadFile, str]] = []
    for idx, f in enumerate(files):
        side = str(parsed_sides[idx]) if idx < len(parsed_sides) else ("front" if idx == 0 else "back" if idx == 1 else "side")
        uploads.append((f, side))

    pref_lang = _normalize_lang(language, current_user)
    user_msg, assistant_msg, detail = await sahayak_chat_service.run_chat_turn(
        db=db,
        chat_id=chat_id,
        user_email=current_user.email,
        message_text=message,
        preferred_language=pref_lang,
        uploads=uploads,
        product_name_hint=product_name_hint,
        client_request_id=client_request_id,
    )
    return SahayakTurnResponse(
        **detail.model_dump(),
        latest_user_message=user_msg,
        latest_assistant_message=assistant_msg,
    )


@router.post("/conversations/{chat_id}/stream")
async def stream_message(
    chat_id: str,
    payload: SahayakChatTurnRequest,
    current_user: UserPublic = Depends(require_roles([UserRole.VIEWER, UserRole.ADMIN])),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> StreamingResponse:
    if not (payload.message or "").strip():
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Please enter a question or speak a message.",
        )
    pref_lang = _normalize_lang(payload.language, current_user)
    user_msg, assistant_msg, detail = await sahayak_chat_service.run_chat_turn(
        db=db,
        chat_id=chat_id,
        user_email=current_user.email,
        message_text=payload.message,
        preferred_language=pref_lang,
        client_request_id=payload.client_request_id,
    )

    async def _sse():
        pieces = re.findall(r"\S+\s*", assistant_msg.content) or [assistant_msg.content]
        chunk_size = 4
        for idx in range(0, len(pieces), chunk_size):
            part = "".join(pieces[idx : idx + chunk_size])
            yield f"data: {json.dumps({'type': 'delta', 'text': part})}\n\n"
        done_payload = {
            "type": "done",
            "user_message": user_msg.model_dump(mode="json"),
            "assistant_message": assistant_msg.model_dump(mode="json"),
            "conversation": detail.model_dump(mode="json"),
        }
        yield f"data: {json.dumps(done_payload)}\n\n"

    return StreamingResponse(
        _sse(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/tts")
async def text_to_speech(
    payload: SahayakTTSRequest,
    _: UserPublic = Depends(get_current_user),
) -> Response:
    try:
        audio_bytes = await sahayak_tts_service.synthesize_speech_mp3(payload.text, payload.language)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Speech synthesis unavailable: {exc}",
        )
    if not audio_bytes:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail="No speakable text provided")
    return Response(
        content=audio_bytes,
        media_type="audio/mpeg",
        headers={"Cache-Control": "no-store"},
    )
