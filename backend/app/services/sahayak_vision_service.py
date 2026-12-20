from __future__ import annotations

import asyncio
import hashlib
import threading
import time
from pathlib import Path
import re
from typing import Any, Dict, List, Optional, Tuple
import uuid

from fastapi import HTTPException, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase

from app.core.categories import DEFAULT_FOOD_CATEGORY, get_category_label, is_food_category
from app.core.config import settings
from app.schemas.evidence import VisualIndicator
from app.schemas.inspection import (
    PackageSide,
    ReadabilityStatus,
    ScanImageRecord,
)
from app.schemas.ocr import FieldExtractionStatus
from app.schemas.sahayak import (
    AssistantLanguage,
    SahayakAttachment,
    SahayakDeclarationFinding,
    SahayakProductAnalysisSummary,
)
from app.services import ocr_service, preprocessing_service, rule_kb_service, storage_service
from app.services.price_review import consolidate_declarations_across_sides
from app.services.declaration_service import (
    infer_product_context_from_ocr,
)
from app.services.evidence_service import _effective_field_info, _evaluate_single_rule


_CONSUMER_FIELD_RULES: List[Tuple[str, str, str]] = [
    ("product_name", "Product / Generic Name", "LM-PCR-R6-1B"),
    ("manufacturer_details", "Manufacturer / Packer / Importer", "LM-PCR-R6-1A"),
    ("net_quantity", "Net Quantity", "LM-PCR-R6-1C"),
    ("mrp", "Maximum Retail Price (MRP)", "LM-PCR-R6-1E"),
    ("unit_sale_price", "Unit Sale Price", "LM-PCR-R6-11"),
    ("mfg_pack_date", "Manufacture / Packing Date", "LM-PCR-R6-1D"),
    ("best_before_expiry", "Best Before / Use By Date", "LM-PCR-R6-1DA"),
    ("consumer_care", "Consumer Care Details", "LM-PCR-R6-2"),
    ("country_of_origin", "Country of Origin", "LM-PCR-R6-1AA"),
]


_LOCALIZED_FIELD_LABELS: Dict[str, Dict[str, str]] = {
    "en": {k: lbl for k, lbl, _ in _CONSUMER_FIELD_RULES},
    "te": {
        "product_name": "వస్తువు పేరు (Product Name)",
        "manufacturer_details": "తయారీదారు / ప్యాకర్ వివరాలు",
        "net_quantity": "నికర పరిమాణం (Net Quantity)",
        "mrp": "గరిష్ట చిల్లర ధర (MRP)",
        "unit_sale_price": "యూనిట్ సేల్ ప్రైస్",
        "mfg_pack_date": "తయారీ / ప్యాకింగ్ తేదీ",
        "best_before_expiry": "Best Before / గడువు తేదీ",
        "consumer_care": "Consumer Care వివరాలు",
        "country_of_origin": "Country of Origin",
    },
    "hi": {
        "product_name": "उत्पाद का नाम (Product Name)",
        "manufacturer_details": "निर्माता / पैकर विवरण",
        "net_quantity": "शुद्ध मात्रा (Net Quantity)",
        "mrp": "अधिकतम खुदरा मूल्य (MRP)",
        "unit_sale_price": "यूनिट सेल प्राइस",
        "mfg_pack_date": "निर्माण / पैकिंग तिथि",
        "best_before_expiry": "Best Before / उपयोग तिथि",
        "consumer_care": "Consumer Care विवरण",
        "country_of_origin": "Country of Origin",
    },
    "roman_te": {
        "product_name": "Product Name",
        "manufacturer_details": "Manufacturer / Packer Details",
        "net_quantity": "Net Quantity",
        "mrp": "MRP (Max Retail Price)",
        "unit_sale_price": "Unit Sale Price",
        "mfg_pack_date": "Manufacture / Packing Date",
        "best_before_expiry": "Best Before / Expiry Date",
        "consumer_care": "Consumer Care Details",
        "country_of_origin": "Country of Origin",
    },
    "roman_hi": {
        "product_name": "Product Name",
        "manufacturer_details": "Manufacturer / Packer Details",
        "net_quantity": "Net Quantity",
        "mrp": "MRP (Max Retail Price)",
        "unit_sale_price": "Unit Sale Price",
        "mfg_pack_date": "Manufacture / Packing Date",
        "best_before_expiry": "Best Before / Expiry Date",
        "consumer_care": "Consumer Care Details",
        "country_of_origin": "Country of Origin",
    },
}


def localized_field_label(field_key: str, lang_mode: str) -> str:
    return _LOCALIZED_FIELD_LABELS.get(lang_mode, _LOCALIZED_FIELD_LABELS["en"]).get(field_key, field_key)


def _localize_side(side: Optional[str], lang_mode: str) -> str:
    s = (side or "uploaded").lower()
    if lang_mode == "te":
        return {"front": "ఫ్రంట్", "back": "బ్యాక్", "side": "సైడ్"}.get(s, "అప్‌లోడ్ చేసిన")
    if lang_mode == "hi":
        return {"front": "फ्रंट", "back": "बैक", "side": "साइड"}.get(s, "अपलोड की गई")
    return s


def _build_localized_finding_explanation(
    *,
    c_status: str,
    field_key: str,
    lang_mode: str,
    side: Optional[str],
    conf: Optional[float],
    ev_msg: Optional[str],
    raw_meta_reason: Optional[str],
) -> str:
    s_lbl = _localize_side(side, lang_mode)
    conf_txt = f"{conf:.1f}%" if conf is not None else ""
    if c_status == "Appears Correct":
        if lang_mode == "te":
            return f"{s_lbl} ఫోటోలో OCR ద్వారా స్పష్టంగా గుర్తించబడింది" + (f" ({conf_txt} విశ్వాసం)." if conf_txt else ".")
        if lang_mode == "hi":
            return f"{s_lbl} फोटो में OCR द्वारा स्पष्ट रूप से पहचाना गया" + (f" ({conf_txt} कॉन्फिडेंस)।" if conf_txt else "।")
        if lang_mode == "roman_te":
            return f"{s_lbl} photo lo OCR dwara spastanga gurthinchabadindi" + (f" ({conf_txt} confidence)." if conf_txt else ".")
        if lang_mode == "roman_hi":
            return f"{s_lbl} photo mein OCR se saaf pehchana gaya" + (f" ({conf_txt} confidence)." if conf_txt else ".")
        return f"Detected on {side or 'uploaded'} image" + (f" ({conf_txt} OCR confidence)." if conf_txt else ".")

    if c_status == "Unreadable":
        if lang_mode == "te":
            return "ఈ భాగంలోని అక్షరాలు మసకగా లేదా తక్కువ కాంట్రాస్ట్‌తో ఉన్నాయి; దయచేసి స్పష్టమైన ఫోటో తీసి మళ్ళీ ప్రయత్నించండి."
        if lang_mode == "hi":
            return "इस हिस्से का टेक्स्ट धुंधला या कम कंट्रास्ट वाला है; कृपया अधिक स्पष्ट फोटो लेकर दोबारा अपलोड करें।"
        if lang_mode == "roman_te":
            return "Ee bhaagam lo aksharalu masaka ga unnayi; dayachesi clear photo teesi upload cheyyandi."
        if lang_mode == "roman_hi":
            return "Is hisse ka text dhundhla hai; kripya ek saaf photo lekar upload karein."
        return raw_meta_reason or "Text area appears too blurry or low-contrast to verify reliably."

    if c_status == "Evidence Insufficient":
        if lang_mode == "te":
            return "ప్రస్తుతం ఉన్న ఫోటోలలో ఈ వివరాలు స్పష్టంగా లేవు లేదా నాణ్యత తక్కువగా ఉంది; బ్యాక్/సైడ్ ఫోటోను అప్‌లోడ్ చేస్తే మరింత ఖచ్చితంగా చూడవచ్చు."
        if lang_mode == "hi":
            return "अपलोड की गई तस्वीरों में यह जानकारी स्पष्ट नहीं है या क्वालिटी कम है; कृपया बैक/साइड फोटो अपलोड करें।"
        if lang_mode == "roman_te":
            return "Prastutam unna photos lo ee vivaralu spastanga levu; back/side photo upload cheste check cheyyavachu."
        if lang_mode == "roman_hi":
            return "Abhi uplabdh photos mein yeh jankari saaf nahi hai; kripya back ya side photo upload karein."
        return "Not clearly captured in the uploaded view(s); upload a clearer or Back/Side photo to check."

    if c_status == "Not Detected":
        if lang_mode == "te":
            return "అప్‌లోడ్ చేసిన ఫోటోలలో OCR దీనిని గుర్తించలేదు; ఇతర ప్యానెల్ ఫోటోలో ఉందో లేదో పరిశీలించండి."
        if lang_mode == "hi":
            return "अपलोड की गई तस्वीरों में OCR को यह घोषणा नहीं मिली; कृपया पैकेट के अन्य हिस्से की फोटो जांचें।"
        if lang_mode == "roman_te":
            return "Upload chesina photos lo OCR idi gurthinchaledu; vere panel photo lo undemo check cheyyandi."
        if lang_mode == "roman_hi":
            return "Upload ki gayi photos mein OCR ko yeh ghoshna nahi mili; packet ke doosre hisse ki photo dekhein."
        return ev_msg or "Declaration was not detected by OCR in the uploaded images."

    if c_status == "Not Applicable":
        if lang_mode == "te":
            if field_key == "country_of_origin":
                return "దేశీయ ఉత్పత్తులకు Country of Origin సాధారణంగా తప్పనిసరి కాదు (దిగుమతి వస్తువులకు మాత్రమే వర్తిస్తుంది)."
            if field_key == "unit_sale_price":
                return "1 kg / 1 L ప్యాకెట్లకు Retail Sale Price మరియు Unit Sale Price సమానంగా ఉంటాయి కాబట్టి ప్రత్యేక USP అవసరం లేదు."
            return ev_msg or "ఈ ఉత్పత్తి రకానికి ఈ నియమం వర్తించదు."
        if lang_mode == "hi":
            if field_key == "country_of_origin":
                return "घरेलू उत्पाद पर Country of Origin सामान्यतः अनिवार्य नहीं है (केवल आयातित वस्तुओं पर लागू)।"
            if field_key == "unit_sale_price":
                return "1 kg / 1 L पैक में Retail Sale Price और Unit Sale Price समान होने से अलग USP आवश्यक नहीं है।"
            return ev_msg or "यह नियम इस उत्पाद पर लागू नहीं होता।"
        if lang_mode == "roman_te":
            if field_key == "country_of_origin":
                return "Domestic products ki Country of Origin avasaram ledu (import goods ki maatrame)."
            return ev_msg or "Ee product ki ee rule varthinchadu."
        if lang_mode == "roman_hi":
            if field_key == "country_of_origin":
                return "Desi products par Country of Origin zaroori nahi hai (sirf imported goods par lagu hai)."
            return ev_msg or "Yeh niyam is product par lagu nahi hota."
        return ev_msg or "Not applicable to this commodity/package size."

    # Potential Issue
    if lang_mode == "te":
        if field_key == "mrp":
            return "MRP తో పాటు 'inclusive of all taxes' లేదా పూర్తి ధర వివరాలు స్పష్టంగా లేనట్లు కనిపిస్తోంది; అసలు ప్యాకెట్‌పై సరిచూడండి."
        if field_key == "manufacturer_details":
            return "తయారీదారు చిరునామాలో 6 అంకెల PIN కోడ్ లేదా పూర్తి వివరాలు అసంపూర్ణంగా ఉన్నాయి; దయచేసి ప్యాకెట్‌పై సరిచూడండి."
        return "ప్యాకెట్ ఫోటోల మధ్య వ్యత్యాసం లేదా లోపం కనిపిస్తోంది; దయచేసి అసలు ప్యాకెట్‌పై పరిశీలించండి."
    if lang_mode == "hi":
        if field_key == "mrp":
            return "MRP के साथ 'inclusive of all taxes' या कर सहित विवरण अधूरा दिख रहा है; कृपया पैकेट पर सत्यापित करें।"
        if field_key == "manufacturer_details":
            return "निर्माता पते में 6-अंकों का PIN कोड या पूरा पता स्पष्ट नहीं है; कृपया पैकेट पर जांचें।"
        return "लेबल में संभावित कमी या साइड-टू-साइड अंतर दिखा है; कृपया वास्तविक पैकेट पर सत्यापित करें।"
    if lang_mode == "roman_te":
        return "Ee declaration lo samasya leda incomplete details kanipistunnayi; real packet paina check cheyyandi."
    if lang_mode == "roman_hi":
        return "Is declaration mein kami ya antar dikh raha hai; kripya asli packet par verify karein."
    return ev_msg or "Potential issue flagged during OCR check; verify visually on the physical packet."


def compute_recommended_guidance(
    findings: List[SahayakDeclarationFinding],
    conflicts: List[str],
    uploaded_sides: List[str],
) -> str:
    """Return conservative preliminary consumer guidance enum from OCR/rule evidence."""
    if any(f.status == "Potential Issue" for f in findings) or conflicts:
        return "POTENTIAL_LABEL_CONCERN"
    detected_cnt = sum(1 for f in findings if f.detected_value)
    back_present = "back" in {s.lower() for s in uploaded_sides}
    important_unread = sum(
        1
        for f in findings
        if f.field_key in {"mrp", "net_quantity", "manufacturer_details", "best_before_expiry", "consumer_care"}
        and f.status in {"Not Detected", "Evidence Insufficient", "Unreadable"}
    )
    if detected_cnt < 2 or (not back_present and detected_cnt < 4):
        return "INSUFFICIENT_EVIDENCE"
    if important_unread >= 2:
        return "CHECK_BEFORE_PURCHASING"
    return "NO_OBVIOUS_LABEL_CONCERN"


def _user_storage_dir(user_email: str, chat_id: str) -> Path:
    user_hash = hashlib.sha256(user_email.lower().strip().encode("utf-8")).hexdigest()[:16]
    base = (settings.STORAGE_ROOT / "sahayak_chats" / user_hash / chat_id).resolve()
    if not base.is_relative_to(settings.STORAGE_ROOT.resolve()):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid chat storage path")
    for sub in ("raw", "cropped", "preprocessed"):
        (base / sub).mkdir(parents=True, exist_ok=True)
    return base


def resolve_sahayak_image_path(user_email: str, chat_id: str, rel_path: str) -> Path:
    base = _user_storage_dir(user_email, chat_id)
    target = (settings.STORAGE_ROOT / rel_path).resolve()
    if not target.is_relative_to(base) or not target.exists():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Chat image not found")
    return target


def _missing_sides_hint(
    uploaded_sides: List[str],
    findings: List[SahayakDeclarationFinding],
    lang_mode: str,
) -> Tuple[List[str], bool, Optional[str]]:
    """Ask naturally for Back (and Side only when necessary) without forcing all three views."""
    uploaded_set = set(uploaded_sides)
    important_missing = {
        f.field_key
        for f in findings
        if f.field_key in {"mrp", "net_quantity", "manufacturer_details", "consumer_care", "mfg_pack_date"}
        and f.status in {"Not Detected", "Evidence Insufficient", "Unreadable"}
    }

    missing_recommended: List[str] = []
    if "back" not in uploaded_set:
        missing_recommended.append("back")
    elif "side" not in uploaded_set and important_missing:
        missing_recommended.append("side")

    if not missing_recommended or not important_missing:
        return [], False, None

    if "back" in missing_recommended:
        prompts = {
            "en": "Please upload the Back image too, so I can examine the remaining package declarations (such as MRP, Net Quantity, Manufacturer, Dates, and Consumer Care).",
            "te": "మిగిలిన ప్యాకేజీ వివరాలను (MRP, Net Quantity, తయారీదారు చిరునామా, తేదీలు, Consumer Care) పరిశీలించడానికి దయచేసి బ్యాక్ (వెనుక వైపు) ఫోటోను కూడా అప్‌లోడ్ చేయండి.",
            "hi": "कृपया पैकेज की बाकी घोषणाओं (जैसे MRP, Net Quantity, निर्माता पता, तारीखें और Consumer Care) की जांच के लिए बैक (पीछे की तरफ) की फोटो भी अपलोड करें।",
            "roman_te": "Migilina package declarations (MRP, Net Quantity, Manufacturer details, Dates, Consumer Care) check cheyadaniki dayachesi Back side photo kuda upload cheyyandi.",
            "roman_hi": "Baaki package declarations (jaise MRP, Net Quantity, Manufacturer details, Dates, Consumer Care) check karne ke liye kripya Back photo bhi upload karein.",
        }
        return missing_recommended, True, prompts.get(lang_mode, prompts["en"])

    prompts_side = {
        "en": "Some declarations are still not visible on the uploaded views. If they are printed on a gusset or edge panel, please upload the Side image as well.",
        "te": "కొన్ని తప్పనిసరి వివరాలు ఫ్రంట్ మరియు బ్యాక్ ఫోటోలలో కనిపించడం లేదు. అవి ప్యాకెట్ పక్క భాగంలో ముద్రించి ఉంటే దయచేసి Side ఫోటోను కూడా అప్‌లోడ్ చేయండి.",
        "hi": "कुछ जरूरी विवरण अभी अपलोड की गई तस्वीरों में स्पष्ट नहीं दिख रहे हैं। यदि वे किनारे या साइड पैनल पर छपे हैं, तो कृपया Side फोटो भी अपलोड करें।",
        "roman_te": "Konni details front mariyu back photos lo kanipinchadam ledu. Avi packet side panel paina unte Side photo kuda upload cheyyandi.",
        "roman_hi": "Kuch zaroori details front aur back photos mein saaf nahi dikh rahi hain. Agar woh side panel par hain, toh kripya Side photo bhi upload karein.",
    }
    return missing_recommended, True, prompts_side.get(lang_mode, prompts_side["en"])


def _lang_mode(language: AssistantLanguage, script_mode: str = "native") -> str:
    if script_mode == "romanized" and language in ("te", "hi"):
        return f"roman_{language}"
    return language


_CHAT_INFERENCE = threading.BoundedSemaphore(2)


def _read_side(rec, language):
    """Per-conversation, versioned OCR. Never cache generated advice."""
    folder = storage_service.resolve_stored_path(rec.preprocessed_rel_path).parent
    version = ocr_service.get_pipeline_cache_version()
    cache = folder / f"{rec.sha256}-{rec.side.value}-{version}-chat3.json"
    start = time.perf_counter()
    with _CHAT_INFERENCE:
        if cache.is_file():
            try:
                result = ocr_service.ImageOCRResult.model_validate_json(cache.read_bytes())
                if result.image_id == rec.image_id and result.side == rec.side:
                    return result, True, round((time.perf_counter()-start)*1000,1)
            except (OSError, ValueError):
                pass
        result = _extract_sahayak_ocr_for_side(rec, language)
        temp = cache.with_suffix(f".{uuid.uuid4().hex}.tmp")
        temp.write_text(result.model_dump_json(), encoding="utf8")
        temp.replace(cache)
        return result, False, round((time.perf_counter()-start)*1000,1)


def _extract_sahayak_ocr_for_side(
    rec: ScanImageRecord,
    language: AssistantLanguage,
):
    """Use the label script, not the language of the consumer, to decide retries."""
    res = ocr_service.extract_ocr_stage_a(rec, use_cache=True)
    visible = consolidate_declarations_across_sides([res], [rec])
    wanted = (("product_name",) if rec.side == PackageSide.FRONT else
              ("mrp","net_quantity","manufacturer_name","mfg_pack_date","consumer_care","unit_sale_price"))
    missing = {k for k in wanted if not visible.get(k) or not visible[k].normalized_value
               or (visible[k].confidence or 0) < 85 or visible[k].has_conflict}
    if missing:
        if rec.side == PackageSide.FRONT:
            missing.update(("mrp", "net_quantity"))
        res = ocr_service.extract_ocr_stage_b_refine(rec, res, missing, use_cache=True)
    if language in ("hi", "te") and not res.native_text and (
        res.word_count < 5 or (res.script_summary and res.script_summary.non_latin_detected)
    ):
        needs_ml = (
            res.word_count < 12
            or not ocr_service._has_statutory_values(res.raw_full_text)
            or not ocr_service._has_party_or_pin(res.raw_full_text)
        )
        if needs_ml and ocr_service.detect_ocr_engine_capabilities().get("easyocr_installed"):
            try:
                ml_res = ocr_service.extract_ocr_multilingual(rec, languages=(language,), use_cache=True)
                has_native_ml = bool(re.search(r"[\u0900-\u097F\u0C00-\u0C7F]", ml_res.raw_full_text or ""))
                if ml_res.lines and (has_native_ml or len(ml_res.lines) > len(res.lines)):
                    merged = ocr_service._merge_rescued_lines(list(res.lines), ml_res.lines, set())
                    raw_merged = "\n".join(ln.text for ln in merged)
                    total_wt = sum(max(1, len(ln.text)) for ln in merged)
                    mean_conf = (
                        round(sum(ln.confidence * max(1, len(ln.text)) for ln in merged) / total_wt, 2)
                        if merged
                        else res.mean_confidence
                    )
                    res = res.model_copy(
                        update={
                            "ocr_engine": ml_res.ocr_engine,
                            "raw_full_text": raw_merged,
                            "lines": merged,
                            "mean_confidence": mean_conf,
                            "word_count": sum(len(ln.text.split()) for ln in merged),
                            "retry_variants_used": list(
                                dict.fromkeys(list(res.retry_variants_used) + list(ml_res.retry_variants_used))
                            ),
                        }
                    )
            except Exception:
                pass
    return res


async def process_and_analyze_chat_images(
    db: AsyncIOMotorDatabase,
    user_email: str,
    chat_id: str,
    uploads: List[Tuple[UploadFile, str]],
    existing_images_meta: List[Dict[str, Any]],
    language: AssistantLanguage,
    product_name_hint: Optional[str] = None,
    script_mode: str = "native",
) -> Tuple[List[SahayakAttachment], List[Dict[str, Any]], SahayakProductAnalysisSummary]:
    """
    Validate, preprocess (OpenCV), run local RapidOCR, extract declarations,
    and run rule-engine checks strictly in isolated consumer storage (never touching db.inspections).
    """
    chat_dir = _user_storage_dir(user_email, chat_id)
    new_attachments: List[SahayakAttachment] = []
    working_images_meta: List[Dict[str, Any]] = list(existing_images_meta)

    for upload, side_raw in uploads:
        side_str = side_raw.lower().strip()
        if side_str not in {"front", "back", "side"}:
            side_str = "front"
        raw_bytes = await upload.read()
        sha256, mime_type, canonical_ext, _, _, safe_name = await asyncio.to_thread(storage_service.validate_and_inspect_upload,
            raw_bytes, upload.filename or f"{side_str}.jpg"
        )
        if any(m["sha256"] == sha256 for m in working_images_meta):
            continue
        image_id = f"SHK-{uuid.uuid4().hex[:8].upper()}"

        raw_path = chat_dir / "raw" / f"{side_str}_{image_id}{canonical_ext}"
        cropped_path = chat_dir / "cropped" / f"{side_str}_{image_id}.png"
        pre_path = chat_dir / "preprocessed" / f"{side_str}_{image_id}.png"

        cropped_png, preprocessed_png, quality, geometry = await asyncio.to_thread(
            preprocessing_service.preprocess_package_image, raw_bytes
        )
        if quality.retake_required:
            mode = _lang_mode(language, script_mode)
            text = {
                "en":"Retake this side in focus, straight on, with the entire label visible and no glare.",
                "te":"ఈ వైపు వెలుతురు ప్రతిబింబించకుండా, లేబుల్ మొత్తం స్పష్టంగా కనిపించేలా నేరుగా మళ్లీ ఫోటో తీయండి.",
                "hi":"इस तरफ की फिर से सीधी तस्वीर लें। पूरा लेबल साफ़ दिखे और चमक न हो।",
                "roman_te":"Ee vaipu malli photo teeyandi. Merupu lekunda label motham neruga, spashtanga kanipinchali.",
                "roman_hi":"Is taraf ki seedhi tasveer dobara lein. Poora label saaf dikhe aur chamak na ho.",
            }[mode]
            raise HTTPException(422, text)
        await asyncio.gather(*(asyncio.to_thread(path.write_bytes, data) for path,data in
            ((raw_path,raw_bytes),(cropped_path,cropped_png),(pre_path,preprocessed_png))))

        rel_raw = str(raw_path.relative_to(settings.STORAGE_ROOT)).replace("\\", "/")
        rel_crop = str(cropped_path.relative_to(settings.STORAGE_ROOT)).replace("\\", "/")
        rel_pre = str(pre_path.relative_to(settings.STORAGE_ROOT)).replace("\\", "/")

        rec = ScanImageRecord(
            image_id=image_id,
            side=PackageSide(side_str),
            original_filename=safe_name,
            mime_type=mime_type,
            file_size_bytes=len(raw_bytes),
            sha256=sha256,
            raw_rel_path=rel_raw,
            cropped_rel_path=rel_crop,
            preprocessed_rel_path=rel_pre,
            quality=quality,
            geometry=geometry,
        )
        # Replace same side in conversation state if user uploads a replacement for that side
        working_images_meta = [m for m in working_images_meta if m.get("side") != side_str]
        working_images_meta.append(rec.model_dump(mode="json"))

        new_attachments.append(
            SahayakAttachment(
                image_id=image_id,
                side=side_str,  # type: ignore[arg-type]
                filename=safe_name,
                url=f"/api/v1/sahayak/conversations/{chat_id}/images/{image_id}",
                quality_status=quality.readability_status.value,
                blur_score=quality.blur_score,
                brightness=quality.brightness_mean,
                contrast=quality.contrast_std,
                warnings=quality.warnings,
            )
        )

    if not new_attachments:
        raise HTTPException(409, "This image is already in the conversation.")
    scan_records = [ScanImageRecord(**m) for m in working_images_meta]
    results = await asyncio.gather(
        *(asyncio.to_thread(_read_side, rec, language) for rec in scan_records)
    )
    per_image_ocr = [row[0] for row in results]
    for meta, (_, hit, elapsed) in zip(working_images_meta, results):
        meta["chat_ocr_ms"], meta["chat_ocr_reused"] = elapsed, hit
    extracted_map = await asyncio.to_thread(consolidate_declarations_across_sides, per_image_ocr, scan_records)
    extracted_dict = {k: v.model_dump(mode="json") for k, v in extracted_map.items()}
    for key in ("manufacturer_name", "packer_details", "importer_details"):
        party = extracted_dict.get(key) or {}
        if party.get("extracted_value") and not (party.get("meta") or {}).get("role_evidence"):
            extracted_dict["manufacturer_details"] = party
            break

    detected_name = None
    pn_ext = extracted_dict.get("product_name") or {}
    if pn_ext.get("normalized_value") or pn_ext.get("extracted_value"):
        detected_name = (pn_ext.get("meta") or {}).get("cross_side_refined_title") or pn_ext.get("normalized_value") or pn_ext.get("extracted_value")
    final_name = (product_name_hint or "").strip() or detected_name or "Packaged Product"

    inferred_ctx, _ = infer_product_context_from_ocr(
        per_image_ocr,
        {"product_name": final_name, "category": DEFAULT_FOOD_CATEGORY, "is_food": True},
    )

    eff_cat = str(inferred_ctx.get("category") or DEFAULT_FOOD_CATEGORY)
    synthetic_scan_doc: Dict[str, Any] = {
        "scan_id": chat_id,
        "product_context": {
            "product_name": final_name,
            "category": eff_cat,
            "is_food": is_food_category(eff_cat),
            "is_imported": bool(inferred_ctx.get("is_imported")),
            "is_small_pack_under_10g_ml": bool(inferred_ctx.get("is_small_pack_under_10g_ml")),
            "is_small_pack_10_to_20g_ml": bool(inferred_ctx.get("is_small_pack_10_to_20g_ml")),
            "is_pan_masala": bool(inferred_ctx.get("is_pan_masala")),
        },
        "calibration": {"mode": "none"},
        "images": working_images_meta,
        "extracted_declarations": extracted_dict,
        "corrected_declarations": {},
    }

    rules_cursor = db.legal_rules.find({"is_active": True}).sort("rule_id", 1)
    active_rules, snapshot_doc = await asyncio.gather(
        rules_cursor.to_list(length=100), db.rule_set_snapshots.find_one({}, sort=[("created_at", -1)]))
    snapshot_id = (snapshot_doc or {}).get("snapshot_id", "LIVE-KB")

    rule_by_id: Dict[str, Any] = {}
    rule_eval_by_id: Dict[str, Any] = {}
    for idx, rdoc in enumerate(active_rules, start=1):
        rid = rdoc.get("rule_id", "")
        rule_by_id[rid] = rdoc
        ev = _evaluate_single_rule(idx, rdoc, snapshot_id, synthetic_scan_doc)
        if ev is not None:
            rule_eval_by_id[rid] = ev

    lang_mode = _lang_mode(language, script_mode)
    uploaded_sides = [r.side.value for r in scan_records]
    quality_warnings: List[str] = []
    for rec in scan_records:
        s_lbl = _localize_side(rec.side.value, lang_mode)
        if rec.quality.readability_status == ReadabilityStatus.POOR:
            if lang_mode == "te":
                quality_warnings.append(
                    f"{s_lbl} ఫోటో నాణ్యత స్పష్టంగా లేదు (blur {rec.quality.blur_score:.1f}) — కొన్ని వివరాలు సరిగ్గా చదవలేకపోవచ్చు."
                )
            elif lang_mode == "hi":
                quality_warnings.append(
                    f"{s_lbl} फोटो की स्पष्टता कम है (blur {rec.quality.blur_score:.1f}) — लेबल का कुछ हिस्सा अस्पष्ट रह सकता है।"
                )
            elif lang_mode == "roman_te":
                quality_warnings.append(
                    f"{s_lbl} photo clear ga ledu (blur {rec.quality.blur_score:.1f}) — konni details miss avvachu."
                )
            elif lang_mode == "roman_hi":
                quality_warnings.append(
                    f"{s_lbl} photo clear nahi hai (blur {rec.quality.blur_score:.1f}) — kuch details miss ho sakti hain."
                )
            else:
                quality_warnings.append(
                    f"{rec.side.value.title()} image quality is POOR (blur {rec.quality.blur_score:.1f})—declaration reading may be incomplete."
                )
        elif lang_mode == "en":
            for w in rec.quality.warnings:
                if w not in quality_warnings:
                    quality_warnings.append(f"{rec.side.value.title()}: {w}")

    conflicts: List[str] = []
    for k, val in extracted_dict.items():
        if val.get("has_conflict") and val.get("conflict_details"):
            if lang_mode == "te":
                conflicts.append(f"{localized_field_label(k, lang_mode)}: అప్‌లోడ్ చేసిన ఫోటోల మధ్య విభిన్న విలువలు కనిపించాయి.")
            elif lang_mode == "hi":
                conflicts.append(f"{localized_field_label(k, lang_mode)}: अपलोड की गई तस्वीरों में अलग-अलग मान मिले हैं।")
            else:
                conflicts.append(f"{val.get('label', k)}: {val['conflict_details']}")

    findings: List[SahayakDeclarationFinding] = []
    for field_key, field_label, rule_id in _CONSUMER_FIELD_RULES:
        eff_val, _, conf, _, side, _, _, ext_status, meta, _ = _effective_field_info(
            field_key, extracted_dict, {}
        )
        ev = rule_eval_by_id.get(rule_id)
        rdoc = rule_by_id.get(rule_id) or {}
        rule_ref = (
            f"{rdoc.get('rule_number_subrule', rule_id)}"
            if rdoc
            else rule_id
        )
        ver_status = rdoc.get("verification_status")
        raw_meta_reason = (extracted_dict.get(field_key) or {}).get("review_reason")
        ev_msg = ev.message if ev is not None else None

        # Map technical OCR & Rule verdicts cleanly to the 6 consumer-facing statuses
        if ev is not None and ev.visual_indicator == VisualIndicator.NOT_APPLICABLE:
            c_status = "Not Applicable"
        elif ext_status == FieldExtractionStatus.UNREADABLE.value:
            c_status = "Unreadable"
        elif ext_status == FieldExtractionStatus.CONFLICT_DETECTED.value:
            c_status = "Potential Issue"
        elif ext_status == FieldExtractionStatus.NOT_FOUND.value or not eff_val:
            if "back" not in uploaded_sides or (len(uploaded_sides) == 1 and field_key != "product_name"):
                c_status = "Evidence Insufficient"
            else:
                c_status = "Not Detected"
        elif (ext_status == FieldExtractionStatus.NEEDS_MANUAL_REVIEW.value or
              (conf or 0) < max(settings.OCR_LOW_CONFIDENCE_THRESHOLD, 88 if field_key in {"mrp","unit_sale_price","mfg_pack_date"} else 85)):
            c_status = "Evidence Insufficient"
        elif ev is not None and ev.visual_indicator == VisualIndicator.POTENTIAL_ISSUE:
            c_status = "Potential Issue"
        elif ev is not None and ev.visual_indicator == VisualIndicator.REVIEW_REQUIRED:
            c_status = "Evidence Insufficient"
        else:
            c_status = "Appears Correct"

        expl = _build_localized_finding_explanation(
            c_status=c_status,
            field_key=field_key,
            lang_mode=lang_mode,
            side=side,
            conf=conf,
            ev_msg=ev_msg,
            raw_meta_reason=raw_meta_reason,
        )

        findings.append(
            SahayakDeclarationFinding(
                field_key=field_key,
                field_label=localized_field_label(field_key, lang_mode) if lang_mode != "en" else field_label,
                detected_value=eff_val,
                status=c_status,  # type: ignore[arg-type]
                rule_reference=rule_ref,
                verification_status=ver_status,
                explanation=expl,
                side=side,
                confidence=round(float(conf), 1) if conf is not None else None,
            )
        )

    missing_sides, needs_more, follow_prompt = _missing_sides_hint(uploaded_sides, findings, lang_mode)
    cat_label = get_category_label(str(synthetic_scan_doc["product_context"]["category"]))
    correct_cnt = sum(1 for f in findings if f.status == "Appears Correct")
    issue_cnt = sum(1 for f in findings if f.status == "Potential Issue")
    not_det_cnt = sum(1 for f in findings if f.status in {"Not Detected", "Evidence Insufficient", "Unreadable"})

    sides_joined = ", ".join(_localize_side(s, lang_mode) for s in uploaded_sides)
    if lang_mode == "te":
        overall = (
            f"అప్‌లోడ్ చేసిన {sides_joined} చిత్రాల ఆధారంగా **{final_name}** ({cat_label}) పై ప్రాథమిక పరిశీలన: "
            f"{correct_cnt} అంశాలు స్పష్టంగా కనిపిస్తున్నాయి, {issue_cnt} సంభావ్య లోపాలు, {not_det_cnt} అంశాలు స్పష్టంగా గుర్తించబడలేదు/తగిన సాక్ష్యం లేదు."
        )
    elif lang_mode == "hi":
        overall = (
            f"अपलोड की गई {sides_joined} तस्वीरों के आधार पर **{final_name}** ({cat_label}) की प्रारंभिक जांच: "
            f"{correct_cnt} विवरण स्पष्ट पाए गए, {issue_cnt} संभावित समस्याएँ और {not_det_cnt} विवरण नहीं दिखे या अपर्याप्त साक्ष्य हैं।"
        )
    elif lang_mode == "roman_te":
        overall = (
            f"Upload chesina {sides_joined} photos aadharaanga **{final_name}** ({cat_label}) paina prathamika pariseelana: "
            f"{correct_cnt} details clear ga kanipistunnayi, {issue_cnt} potential issues, mariyu {not_det_cnt} details kanipinchaledu."
        )
    elif lang_mode == "roman_hi":
        overall = (
            f"Upload ki gayi {sides_joined} photos ke aadhar par **{final_name}** ({cat_label}) ki prarambhik jaanch: "
            f"{correct_cnt} details saaf mili hain, {issue_cnt} potential issues aur {not_det_cnt} details nahi mili ya adhoori hain."
        )
    else:
        overall = (
            f"Preliminary OCR screening of **{final_name}** ({cat_label}) across {sides_joined} view(s): "
            f"{correct_cnt} item(s) appear detected, {issue_cnt} potential issue(s), and {not_det_cnt} item(s) not detected or needing clearer/additional views."
        )

    analysis = SahayakProductAnalysisSummary(
        product_name=final_name,
        category=str(synthetic_scan_doc["product_context"]["category"]),
        uploaded_sides=uploaded_sides,
        missing_recommended_sides=missing_sides,
        needs_more_images=needs_more,
        follow_up_image_prompt=follow_prompt,
        overall_summary=overall,
        recommended_guidance=compute_recommended_guidance(findings, conflicts, uploaded_sides),
        quality_warnings=quality_warnings,
        conflicts=conflicts,
        findings=findings,
    )
    return new_attachments, working_images_meta, analysis


def relocalize_analysis(
    analysis: SahayakProductAnalysisSummary,
    language: AssistantLanguage,
    script_mode: str = "native",
) -> SahayakProductAnalysisSummary:
    """Re-render cached OCR analysis labels, summary, and prompts in the requested target language/script."""
    lang_mode = _lang_mode(language, script_mode)
    new_findings: List[SahayakDeclarationFinding] = []
    for f in analysis.findings:
        expl = _build_localized_finding_explanation(
            c_status=f.status,
            field_key=f.field_key,
            lang_mode=lang_mode,
            side=f.side,
            conf=f.confidence,
            ev_msg=f.explanation if lang_mode == "en" else None,
            raw_meta_reason=None,
        )
        new_findings.append(
            f.model_copy(
                update={
                    "field_label": localized_field_label(f.field_key, lang_mode),
                    "explanation": expl,
                }
            )
        )

    missing_sides, needs_more, follow_prompt = _missing_sides_hint(
        analysis.uploaded_sides, new_findings, lang_mode
    )
    cat_label = get_category_label(analysis.category)
    final_name = analysis.product_name or "Packaged Product"
    sides_joined = ", ".join(_localize_side(s, lang_mode) for s in analysis.uploaded_sides)
    correct_cnt = sum(1 for f in new_findings if f.status == "Appears Correct")
    issue_cnt = sum(1 for f in new_findings if f.status == "Potential Issue")
    not_det_cnt = sum(1 for f in new_findings if f.status in {"Not Detected", "Evidence Insufficient", "Unreadable"})

    if lang_mode == "te":
        overall = (
            f"అప్‌లోడ్ చేసిన {sides_joined} చిత్రాల ఆధారంగా **{final_name}** ({cat_label}) పై ప్రాథమిక పరిశీలన: "
            f"{correct_cnt} అంశాలు స్పష్టంగా కనిపిస్తున్నాయి, {issue_cnt} సంభావ్య లోపాలు, {not_det_cnt} అంశాలు స్పష్టంగా గుర్తించబడలేదు/తగిన సాక్ష్యం లేదు."
        )
    elif lang_mode == "hi":
        overall = (
            f"अपलोड की गई {sides_joined} तस्वीरों के आधार पर **{final_name}** ({cat_label}) की प्रारंभिक जांच: "
            f"{correct_cnt} विवरण स्पष्ट पाए गए, {issue_cnt} संभावित समस्याएँ और {not_det_cnt} विवरण नहीं दिखे या अपर्याप्त साक्ष्य हैं।"
        )
    elif lang_mode == "roman_te":
        overall = (
            f"Upload chesina {sides_joined} photos aadharaanga **{final_name}** ({cat_label}) paina prathamika pariseelana: "
            f"{correct_cnt} details clear ga kanipistunnayi, {issue_cnt} potential issues, mariyu {not_det_cnt} details kanipinchaledu."
        )
    elif lang_mode == "roman_hi":
        overall = (
            f"Upload ki gayi {sides_joined} photos ke aadhar par **{final_name}** ({cat_label}) ki prarambhik jaanch: "
            f"{correct_cnt} details saaf mili hain, {issue_cnt} potential issues aur {not_det_cnt} details nahi mili ya adhoori hain."
        )
    else:
        overall = (
            f"Preliminary OCR screening of **{final_name}** ({cat_label}) across {sides_joined} view(s): "
            f"{correct_cnt} item(s) appear detected, {issue_cnt} potential issue(s), and {not_det_cnt} item(s) not detected or needing clearer/additional views."
        )

    return analysis.model_copy(
        update={
            "overall_summary": overall,
            "missing_recommended_sides": missing_sides,
            "needs_more_images": needs_more,
            "follow_up_image_prompt": follow_prompt,
            "findings": new_findings,
        }
    )
