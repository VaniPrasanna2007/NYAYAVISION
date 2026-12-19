from __future__ import annotations

from collections import OrderedDict
import hashlib
import re
import threading
from typing import Tuple

import edge_tts

VOICE_MAP = {
    "en": "en-IN-NeerjaNeural",
    "hi": "hi-IN-SwaraNeural",
    "te": "te-IN-ShrutiNeural",
}

_TTS_CACHE_LOCK = threading.Lock()
_TTS_CACHE: OrderedDict[Tuple[str, str], bytes] = OrderedDict()
_MAX_CACHE_ITEMS = 64


def prepare_text_for_speech(text: str, language: str) -> str:
    """Clean markdown formatting, citations, and UI metadata so TTS speaks natural prose."""
    cleaned = text or ""
    # Strip trailing Sources / Citations / Verification Status blocks so technical metadata isn't read aloud
    cleaned = re.split(
        r"\n\s*(?:\*\*)?(?:Sources\s*&\s*Verification\s*Status|ఆధారాలు\s*&\s*చట్టపరమైన\s*స్థితి|संदर्भ\s*एवं\s*सत्यापन\s*स्थिति)\s*:?(?:\*\*)?",
        cleaned,
        maxsplit=1,
        flags=re.I,
    )[0]
    # Remove inline parenthetical verification/citation tags like (Ref: ... PENDING_LEGAL_REVIEW)
    cleaned = re.sub(r"\*\(Ref:[^)]*\)\*", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\((?:LM-PCR-[A-Z0-9-]+|PENDING_LEGAL_REVIEW|NOT_YET_EFFECTIVE)\)", "", cleaned, flags=re.I)
    cleaned = re.sub(r"`(?:PENDING_LEGAL_REVIEW|NOT_YET_EFFECTIVE|NOT_DETECTED|POTENTIAL_ISSUES)`", "", cleaned, flags=re.I)
    cleaned = re.sub(r"\b(?:PENDING_LEGAL_REVIEW|NOT_YET_EFFECTIVE)\b", "", cleaned, flags=re.I)

    # Strip markdown links keeping visible label, images, headings, tables, horizontal rules
    cleaned = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", cleaned)
    cleaned = re.sub(r"^\s*#{1,6}\s+", "", cleaned, flags=re.M)
    cleaned = re.sub(r"^\s*[-*_]{3,}\s*$", "", cleaned, flags=re.M)
    cleaned = re.sub(r"^\s*[-*•]\s+", "", cleaned, flags=re.M)
    cleaned = re.sub(r"\|[-:]+\|", " ", cleaned)
    cleaned = cleaned.replace("|", ", ")
    cleaned = re.sub(r"[`*_#>~]", "", cleaned)
    cleaned = re.sub(r"https?://\S+", "", cleaned)

    # Speak currency & statutory notation clearly
    if language == "te":
        cleaned = re.sub(r"₹\s*([0-9]+(?:\.[0-9]+)?)/?-?", r"\1 రూపాయలు", cleaned)
        cleaned = re.sub(r"\bRs\.?\s*([0-9]+(?:\.[0-9]+)?)/?-?", r"\1 రూపాయలు", cleaned, flags=re.I)
    elif language == "hi":
        cleaned = re.sub(r"₹\s*([0-9]+(?:\.[0-9]+)?)/?-?", r"\1 रुपये", cleaned)
        cleaned = re.sub(r"\bRs\.?\s*([0-9]+(?:\.[0-9]+)?)/?-?", r"\1 रुपये", cleaned, flags=re.I)
    else:
        cleaned = re.sub(r"₹\s*([0-9]+(?:\.[0-9]+)?)/?-?", r"\1 rupees", cleaned)
        cleaned = re.sub(r"\bRs\.?\s*([0-9]+(?:\.[0-9]+)?)/?-?", r"\1 rupees", cleaned, flags=re.I)

    cleaned = re.sub(r"\bG\.S\.R\.?\s*", "G S R ", cleaned, flags=re.I)
    cleaned = re.sub(r"\bMRP\b", "M R P", cleaned)
    cleaned = re.sub(r"\bOCR\b", "O C R", cleaned)
    cleaned = re.sub(r"\bFSSAI\b", "F S S A I", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned[:3800]


async def synthesize_speech_mp3(text: str, language: str) -> bytes:
    """Synthesize MP3 audio in Telugu, Hindi, or English using Microsoft neural voices."""
    lang = language if language in VOICE_MAP else "en"
    spoken = prepare_text_for_speech(text, lang)
    if not spoken:
        return b""

    digest = hashlib.sha256(spoken.encode("utf-8")).hexdigest()[:24]
    cache_key = (lang, digest)
    with _TTS_CACHE_LOCK:
        cached = _TTS_CACHE.get(cache_key)
        if cached is not None:
            _TTS_CACHE.move_to_end(cache_key)
            return cached

    voice = VOICE_MAP[lang]
    communicate = edge_tts.Communicate(spoken, voice=voice)
    chunks = bytearray()
    async for msg in communicate.stream():
        if msg.get("type") == "audio":
            chunks.extend(msg.get("data", b""))

    audio_bytes = bytes(chunks)
    if audio_bytes:
        with _TTS_CACHE_LOCK:
            _TTS_CACHE[cache_key] = audio_bytes
            while len(_TTS_CACHE) > _MAX_CACHE_ITEMS:
                _TTS_CACHE.popitem(last=False)
    return audio_bytes
