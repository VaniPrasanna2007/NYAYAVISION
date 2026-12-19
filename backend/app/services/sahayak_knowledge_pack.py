from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class KnowledgeTopic:
    topic_id: str
    keywords: tuple[str, ...]
    rule_ids: tuple[str, ...]
    responses: Dict[str, str]
    simple_responses: Dict[str, str]


DOMAIN_OUT_OF_SCOPE: Dict[str, str] = {
    "en": (
        "I am **NYAYA SAHAYAK**, the NYAYA VISION project assistant. "
        "I can help with packaged commodity labels, food labelling awareness, Legal Metrology rules, "
        "MRP and net quantity questions, and consumer rights."
    ),
    "te": (
        "నేను **NYAYA SAHAYAK**, NYAYA VISION ప్రాజెక్ట్ సహాయకుడిని. "
        "ప్యాకేజ్డ్ వస్తువుల లేబుల్స్, ఆహార ఉత్పత్తుల వివరాలు, Legal Metrology నిబంధనలు, MRP, Net Quantity మరియు వినియోగదారుల హక్కుల గురించి మాత్రమే నేను సహాయం చేయగలను."
    ),
    "hi": (
        "मैं **NYAYA SAHAYAK** हूँ, NYAYA VISION प्रोजेक्ट का सहायक। "
        "मैं पैकेज्ड उत्पादों के लेबल, खाद्य लेबलिंग जानकारी, Legal Metrology नियमों, MRP, शुद्ध मात्रा और उपभोक्ता अधिकारों से जुड़े प्रश्नों में आपकी सहायता कर सकता हूँ।"
    ),
    "roman_te": (
        "Nenu **NYAYA SAHAYAK**, NYAYA VISION project assistant ni. "
        "Nenu packaged food labels, Legal Metrology rules, MRP, Net Quantity mariyu consumer rights gurinchi maatrame sahayam cheyyagalanu."
    ),
    "roman_hi": (
        "Main **NYAYA SAHAYAK** hoon, NYAYA VISION project ka assistant. "
        "Main packaged food labels, Legal Metrology rules, MRP, Net Quantity aur consumer rights se jude sawalon mein madad kar sakta hoon."
    ),
}

UNSUPPORTED_LANGUAGE_NOTICE: Dict[str, str] = {
    "en": (
        "NYAYA SAHAYAK currently supports **Telugu (తెలుగు)**, **English**, and **Hindi (हिन्दी)** — including Romanized Telugu and Hindi. "
        "You can simply write directly in any of these three languages anytime."
    ),
    "te": (
        "NYAYA SAHAYAK ప్రస్తుతం **తెలుగు**, **ఇంగ్లీష్ (English)** మరియు **హిందీ (हिन्दी)** భాషలకు మాత్రమే మద్దతు ఇస్తుంది. "
        "మీరు ఎప్పుడైనా ఈ మూడు భాషలలో ఏదైనా నేరుగా టైప్ చేసి అడగవచ్చు."
    ),
    "hi": (
        "NYAYA SAHAYAK वर्तमान में केवल **हिन्दी**, **अंग्रेज़ी (English)** और **तेलुगु (తెలుగు)** भाषाओं का समर्थन करता है। "
        "आप कभी भी इनमें से किसी भी भाषा में सीधे अपना प्रश्न लिख सकते हैं।"
    ),
    "roman_te": (
        "NYAYA SAHAYAK prastutam **Telugu**, **English**, mariyu **Hindi** bhashalaku maatrame support istundi. "
        "Meeru eppudaina ee moodu bhashalalo edaina direct ga type chesi adagavachu."
    ),
    "roman_hi": (
        "NYAYA SAHAYAK abhi sirf **Hindi**, **English**, aur **Telugu** bhashaon ko support karta hai. "
        "Aap kabhi bhi in teenon mein se kisi bhi bhasha mein seedha likh kar pooch sakte hain."
    ),
}


TOPICS: List[KnowledgeTopic] = [
    KnowledgeTopic(
        topic_id="nyaya_vision_overview",
        keywords=(
            "nyaya vision", "what is nyaya", "about project", "purpose", "objective",
            "architecture", "tech stack", "how does nyaya vision work", "about nyaya vision",
            "న్యాయ విజన్", "ఈ ప్రాజెక్ట్ ఏంటి", "ప్రాజెక్ట్ గురించి", "ఎలా పనిచేస్తుంది",
            "न्याय विजन", "प्रोजेक्ट क्या है", "कैसे काम करता", "यह सिस्टम क्या है",
        ),
        rule_ids=("LM-PCR-R3-SCOPE", "LM-PCR-R6-1E"),
        responses={
            "en": (
                "**NYAYA VISION** is an AI-assisted packaged commodity label inspection system. "
                "It examines photographs of packaged products, extracts printed declarations using local OCR, checks applicable Legal Metrology requirements, and helps users spot potential labelling issues.\n\n"
                "**How the workflow runs:**\n"
                "1. **Image Capture & Quality Check:** Accepts Front, Back, and Side photographs and uses **OpenCV** to check blur, brightness, and contrast while keeping the original photos untouched.\n"
                "2. **OCR & Declaration Extraction:** Uses local **RapidOCR** to read text and identify Product Name, MRP, Net Quantity, Manufacturer/Packer details, Manufacture/Best Before dates, and Consumer Care contact.\n"
                "3. **Legal Rule Screening:** Checks active **Legal Metrology (Packaged Commodities) Rules, 2011** stored in MongoDB with Gazette citations and distinguishes food provisions governed by **FSSAI Act, 2006**.\n"
                "4. **Evidence & Reports:** Links every finding to highlighted boxes on original images and prepares **PDF** and editable **DOCX** screening dossiers.\n"
                "5. **Three User Roles:** **Field Inspector** (capture & submit), **Reviewer** (verify, approve, or return), and **Viewer** (use **NYAYA SAHAYAK** for consumer guidance)."
            ),
            "te": (
                "**NYAYA VISION** అనేది ప్యాకేజ్డ్ ఉత్పత్తుల లేబుల్స్‌ను AI మరియు OCR సహాయంతో పరిశీలించే వ్యవస్థ. "
                "ఇది ప్యాకెట్ ఫోటోలను విశ్లేషించి, ముద్రించిన వివరాలను చదివి, **Legal Metrology** నిబంధనల ప్రకారం ఏవైనా లోపాలు ఉన్నాయో లేదో గుర్తించడంలో సహాయపడుతుంది.\n\n"
                "**ఇది పనిచేసే విధానం:**\n"
                "1. **ఫోటో నాణ్యత తనిఖీ:** ప్యాకెట్ Front, Back, Side ఫోటోలను స్వీకరించి **OpenCV** ద్వారా బ్లర్, వెలుతురు మరియు స్పష్టతను పరిశీలిస్తుంది (అసలు ఫోటోలను ఏమాత్రం మార్చదు).\n"
                "2. **స్థానిక OCR & వివరాల గుర్తింపు:** **RapidOCR** సహాయంతో వస్తువు పేరు, MRP, Net Quantity, తయారీదారు చిరునామా, తేదీలు మరియు Consumer Care వివరాలను వేరు చేస్తుంది.\n"
                "3. **నియమాల పరిశీలన:** గెజిట్ నిబంధనలతో పోల్చి ప్రాథమిక తనిఖీ చేస్తుంది; ఆహార వస్తువుల విషయంలో **FSSAI Act, 2006** నియమాలను వేరుగా చూపుతుంది.\n"
                "4. **సాక్ష్యం & నివేదికలు:** ప్రతి ఫలితాన్ని అసలు ఫోటోపై చూపిస్తూ **PDF** మరియు **DOCX** నివేదికలను తయారు చేస్తుంది.\n"
                "5. **మూడు పాత్రలు:** **Inspector** (స్కానింగ్ & సమర్పణ), **Reviewer** (స్వతంత్ర తనిఖీ & ఆమోదం), మరియు **Viewer** (**NYAYA SAHAYAK** సహాయకుడు)."
            ),
            "hi": (
                "**NYAYA VISION** एक AI-सहायता प्राप्त पैकेज्ड उत्पाद लेबल जांच प्रणाली है। "
                "यह पैकेट की तस्वीरों का विश्लेषण करती है, लेबल पर छपी घोषणाओं को पढ़ती है, लागू **Legal Metrology** नियमों की जांच करती है और संभावित लेबलिंग कमियों को पहचानने में मदद करती है।\n\n"
                "**मुख्य प्रक्रिया:**\n"
                "1. **इमेज और गुणवत्ता जांच:** पैकेट की Front, Back और Side फोटो लेकर **OpenCV** से धुंधलेपन, रोशनी और स्पष्टता की जांच होती है (मूल फोटो सुरक्षित रहती है)।\n"
                "2. **स्थानीय OCR व विवरण पहचान:** **RapidOCR** से टेक्स्ट पढ़कर उत्पाद का नाम, MRP, Net Quantity, निर्माता विवरण, तारीखें और Consumer Care संपर्क निकाला जाता है।\n"
                "3. **नियम मूल्यांकन:** आधिकारिक **Legal Metrology (Packaged Commodities) Rules, 2011** से मिलान किया जाता है और खाद्य पदार्थों पर **FSSAI Act, 2006** के नियमों को अलग रखा जाता है।\n"
                "4. **साक्ष्य और रिपोर्ट:** हर बिंदु को फोटो के सही हिस्से से जोड़कर **PDF** और **DOCX** रिपोर्ट तैयार की जाती है।\n"
                "5. **तीन भूमिकाएं:** **Inspector** (स्कैन व सबमिट), **Reviewer** (स्वतंत्र सत्यापन व अनुमोदन) और **Viewer** (**NYAYA SAHAYAK** उपभोक्ता सहायक)।"
            ),
            "roman_te": (
                "**NYAYA VISION** anedi packaged commodity labels ni AI mariyu local OCR sahayanto pariseelinche vyavastha. "
                "Idi packet photos scan chesi, MRP, Net Quantity, Manufacturer details, Dates mariyu Consumer Care lanti declarations chadavadam dwara Legal Metrology rules check cheyyadaniki sahayam chestundi.\n\n"
                "**Main workflow:**\n"
                "1. **Photo Quality Check:** Front, Back, Side photos teeskoni OpenCV tho blur mariyu clarity check chestundi.\n"
                "2. **OCR Extraction:** RapidOCR dwara printed details ni extract chesi fields lo amarchutundi.\n"
                "3. **Legal Screening:** Packaged Commodities Rules, 2011 tho compare chesi preliminary issues chupistundi.\n"
                "4. **Roles:** **Inspector** scan chestaru, **Reviewer** verify & approve chestaru, mariyu **Viewer** NYAYA SAHAYAK ni upayoginchukovacchu."
            ),
            "roman_hi": (
                "**NYAYA VISION** ek AI-assisted packaged product label inspection system hai. "
                "Yeh packet ki photos analyze karke local OCR se printed declarations padhta hai, Legal Metrology rules check karta hai aur labelling ki sambhavit kamiyon ko pehchanne mein madad karta hai.\n\n"
                "**Kaam karne ka tarika:**\n"
                "1. **Photo Quality:** Front, Back aur Side photos lekar OpenCV se blur aur clarity check hoti hai.\n"
                "2. **OCR Extraction:** RapidOCR se MRP, Net Quantity, Manufacturer address, Dates aur Consumer Care nikala jata hai.\n"
                "3. **Rule Verification:** Packaged Commodities Rules, 2011 ke aadhar par screening hoti hai.\n"
                "4. **Roles:** **Inspector** scan karte hain, **Reviewer** verify karte hain, aur **Viewer** NYAYA SAHAYAK use karte hain."
            ),
        },
        simple_responses={
            "en": (
                "**NYAYA VISION** inspects packaged product photos, reads label declarations with local OCR, "
                "and screens them against India's Legal Metrology rules so inspectors, reviewers, and consumers can spot missing or unclear details."
            ),
            "te": (
                "**NYAYA VISION** ప్యాకెట్ ఫోటోలను స్కాన్ చేసి, లేబుల్ పై ఉన్న MRP, బరువు మరియు తయారీదారు వివరాలను చదివి, "
                "Legal Metrology నిబంధనల ప్రకారం లోపాలు ఉన్నాయో లేదో తనిఖీ చేసే వ్యవస్థ."
            ),
            "hi": (
                "**NYAYA VISION** पैकेट की फोटो स्कैन करके MRP, वजन और निर्माता जैसी जानकारी पढ़ता है "
                "और Legal Metrology नियमों के अनुसार लेबल की जांच करने में मदद करता है।"
            ),
            "roman_te": (
                "**NYAYA VISION** packet photos scan chesi, MRP, Net Quantity, mariyu Manufacturer details ni OCR tho chadivi Legal Metrology rules prakaram check chese system."
            ),
            "roman_hi": (
                "**NYAYA VISION** packet photos scan karke MRP, weight aur manufacturer jaise details padhta hai aur Legal Metrology rules ke hisab se check karta hai."
            ),
        },
    ),
    KnowledgeTopic(
        topic_id="project_background",
        keywords=(
            "nyaya tech", "who built", "team", "background", "about project",
            "ఎవరు తయారు", "किसने बनाया",
        ),
        rule_ids=(),
        responses={
            "en": (
                "NYAYA VISION was developed by **Team NYAYA TECH** as an AI-assisted compliance screening platform for *Legal Metrology (Packaged Commodities) Rules, 2011*. "
                "For this release, automated inspection focuses specifically on **five packaged food categories** (`Biscuits & Bakery`, `Chips & Snacks`, `Cereals & Grains`, `Packaged Drinking Water`, and `Edible Oils`)."
            ),
            "te": (
                "NYAYA VISION ను **Team NYAYA TECH** *Legal Metrology (Packaged Commodities) Rules, 2011* కింద ప్యాకేజ్డ్ ఉత్పత్తుల లేబుల్ తనిఖీ కోసం రూపొందించింది. "
                "ప్రస్తుత వెర్షన్‌లో ఆటోమేటెడ్ తనిఖీ **5 ప్యాకేజ్డ్ ఆహార వర్గాలపై** (బిస్కెట్లు, చిప్స్, ధాన్యాలు, తాగునీరు, వంట నూనెలు) దృష్టి పెడుతుంది."
            ),
            "hi": (
                "NYAYA VISION को **Team NYAYA TECH** द्वारा *Legal Metrology (Packaged Commodities) Rules, 2011* के अंतर्गत पैकेज्ड उत्पादों की लेबल जांच के लिए विकसित किया गया है। "
                "वर्तमान रिलीज़ में स्वचालित जांच मुख्य रूप से **5 पैकेज्ड खाद्य श्रेणियों** (बिस्किट, चिप्स, अनाज, पीने का पानी और खाद्य तेल) पर केंद्रित है।"
            ),
            "roman_te": (
                "NYAYA VISION nu **Team NYAYA TECH** Legal Metrology (Packaged Commodities) Rules, 2011 kosam design chesindi. "
                "Prastutam automated inspection 5 packaged food categories paina focus chestundi."
            ),
            "roman_hi": (
                "NYAYA VISION ko **Team NYAYA TECH** ne Legal Metrology (Packaged Commodities) Rules, 2011 ke liye banaya hai. "
                "Abhi automated inspection 5 packaged food categories par focus karta hai."
            ),
        },
        simple_responses={
            "en": "NYAYA VISION was built by Team NYAYA TECH for Legal Metrology packaged label compliance screening.",
            "te": "NYAYA VISION ను Team NYAYA TECH ప్యాకేజ్డ్ ఉత్పత్తుల లేబుల్ తనిఖీ కోసం రూపొందించింది.",
            "hi": "NYAYA VISION को Team NYAYA TECH ने पैकेज्ड उत्पाद लेबल जांच के लिए बनाया है।",
            "roman_te": "NYAYA VISION nu Team NYAYA TECH packaged label compliance kosam tayaru chesindi.",
            "roman_hi": "NYAYA VISION ko Team NYAYA TECH ne packaged label compliance ke liye banaya hai.",
        },
    ),
    KnowledgeTopic(
        topic_id="inspector_role",
        keywords=(
            "what does an inspector", "inspector role", "field inspector", "inspector do", "inspector workflow",
            "batch screening", "single product inspection", "ocr correction", "reopen", "inspector",
            "ఇన్‌స్పెక్టర్ ఏమి చేస్తారు", "ఇన్‌స్పెక్టర్ పాత్ర", "ఇన్‌స్పెక్టర్ పని",
            "इंस्पेक्टर क्या करता", "इंस्पेक्टर की भूमिका", "फील्ड इंस्पेक्टर",
        ),
        rule_ids=(),
        responses={
            "en": (
                "A **Field Inspector** handles product capture, OCR review, and submission:\n\n"
                "1. **Upload Photos:** Runs **Single Product Inspection** or **Batch Package Screening** with Front, Back, and Side packaging photographs.\n"
                "2. **Review Quality & OCR:** Checks OpenCV blur/contrast warnings, extracted declarations, bounding boxes, and cross-side conflicts.\n"
                "3. **Correct OCR Safely:** Enters manual corrections where printed ink was faint without overwriting the original raw OCR audit trail.\n"
                "4. **Submit & Track:** Reviews preliminary Legal Metrology results, adds inspector notes, submits to the Review Queue, handles returned inspections, and exports **PDF / DOCX** reports.\n\n"
                "_Role safeguard: Inspectors cannot approve their own inspections or edit user accounts and legal source rules._"
            ),
            "te": (
                "NYAYA VISION లో **Field Inspector** తనిఖీని ప్రారంభించి సమర్పించే ముఖ్యమైన పాత్ర పోషిస్తారు:\n\n"
                "1. **ఫోటోలు అప్‌లోడ్ చేయడం:** Single Product Inspection లేదా Batch Screening ద్వారా Front, Back, Side ఫోటోలను అప్‌లోడ్ చేస్తారు.\n"
                "2. **OCR & నాణ్యత పరిశీలన:** OpenCV నాణ్యత హెచ్చరికలు, OCR గుర్తించిన వివరాలు మరియు వివిధ వైపుల మధ్య తేడాలను చూస్తారు.\n"
                "3. **OCR సవరణలు:** అసలు OCR రికార్డును మార్చకుండానే తప్పుగా చదివిన అక్షరాలను సరిచేస్తారు.\n"
                "4. **సమర్పణ & నివేదికలు:** గమనికలు జోడించి **Reviewer** కు పంపిస్తారు, వెనక్కి వచ్చిన కేసులను సరిచేస్తారు మరియు PDF/DOCX నివేదికలు డౌన్‌లోడ్ చేస్తారు.\n\n"
                "_భద్రతా నియమం: ఇన్‌స్పెక్టర్ తన సొంత తనిఖీని తానే అప్రూవ్ చేయలేరు._"
            ),
            "hi": (
                "NYAYA VISION में **Field Inspector** उत्पाद की जांच शुरू करके समीक्षा के लिए भेजते हैं:\n\n"
                "1. **फोटो अपलोड करना:** Single Product Inspection या Batch Screening में Front, Back और Side तस्वीरें अपलोड करते हैं।\n"
                "2. **OCR और गुणवत्ता जांच:** OpenCV के धुंधलेपन/रोशनी अलर्ट, निकाले गए विवरण और साइड-टू-साइड अंतर देखते हैं।\n"
                "3. **मैनुअल सुधार:** मूल OCR डेटा को सुरक्षित रखते हुए गलत पढ़ी गई घोषणाओं में सुधार दर्ज करते हैं।\n"
                "4. **सबमिट और रिपोर्ट:** नोट्स जोड़कर **Reviewer** के पास भेजते हैं, लौटाए गए केस री-ओपन करते हैं और PDF/DOCX रिपोर्ट निकालते हैं।\n\n"
                "_नियम: इंस्पेक्टर अपने द्वारा बनाया गया निरीक्षण स्वयं Approve नहीं कर सकते।_"
            ),
            "roman_te": (
                "NYAYA VISION lo **Field Inspector** packet capture nundi submission varaku pani chestaru:\n\n"
                "1. Single Product leda Batch Screening lo Front, Back, Side photos upload chestaru.\n"
                "2. OpenCV quality warnings mariyu OCR extracted details verify chestaru.\n"
                "3. Original OCR record ni preserve chestu manual corrections add cheyyavachu.\n"
                "4. Notes rasi Reviewer ku submit chestaru mariyu PDF/DOCX reports download chestaru."
            ),
            "roman_hi": (
                "NYAYA VISION mein **Field Inspector** packet scan aur submission ka kaam karte hain:\n\n"
                "1. Single Product ya Batch Screening mein Front, Back aur Side photos upload karte hain.\n"
                "2. OpenCV clarity alerts aur OCR details check karte hain.\n"
                "3. Original OCR safe rakhkar zaroorat padne par manual corrections enter karte hain.\n"
                "4. Notes add karke Reviewer ko submit karte hain aur PDF/DOCX reports download karte hain."
            ),
        },
        simple_responses={
            "en": "An **Inspector** uploads package photos, checks OCR-extracted declarations, fixes OCR misreads cleanly, and submits inspections for independent review.",
            "te": "**Inspector** ప్యాకెట్ ఫోటోలు అప్‌లోడ్ చేసి, OCR వివరాలను సరిచూసి, అవసరమైతే సవరించి Reviewer తనిఖీ కోసం పంపిస్తారు.",
            "hi": "**Inspector** पैकेट की फोटो अपलोड करते हैं, OCR विवरण जांचते हैं, त्रुटि सुधारते हैं और केस को Reviewer के पास भेजते हैं।",
            "roman_te": "**Inspector** packet photos upload chesi, OCR check chesi, corrections add chesi Reviewer ki submit chestaru.",
            "roman_hi": "**Inspector** packet photos upload karke, OCR verify karke aur corrections daalkar Reviewer ko submit karte hain.",
        },
    ),
    KnowledgeTopic(
        topic_id="reviewer_role",
        keywords=(
            "what does a reviewer", "reviewer role", "reviewer do", "review queue", "claim inspection",
            "approve or return", "review history", "reviewer",
            "రివ్యూయర్ ఏమి చేస్తారు", "రివ్యూయర్ పాత్ర", "రివ్యూ క్యూ",
            "रिव्यूअर क्या करता", "रिव्यूअर की भूमिका", "रिव्यू क्यू",
        ),
        rule_ids=(),
        responses={
            "en": (
                "A **Reviewer** independently verifies inspections submitted by Field Inspectors:\n\n"
                "1. **Review Queue:** Works through **Assigned to Me** and **All Accessible** submitted cases, ordered newest-first.\n"
                "2. **Claim Ownership:** Claims unassigned cases (`Assign to Me & Start Review`) before finalizing decisions.\n"
                "3. **Audit Evidence:** Inspects original photos, zoomable bounding boxes, OCR confidence scores, and Inspector edits in the Evidence Viewer.\n"
                "4. **Final Decision:** Verifies or updates rule statuses, adds comments, and either **Approves** the record or **Returns** it to the Inspector with a written reason. Decisions appear in **Review History**.\n\n"
                "_Role safeguard: Reviewers cannot scan new official inspections, alter legal rules, or approve an inspection they created._"
            ),
            "te": (
                "NYAYA VISION లో **Reviewer** ఇన్‌స్పెక్టర్లు పంపిన తనిఖీలను స్వతంత్రంగా పరిశీలించి తుది నిర్ణయం తీసుకుంటారు:\n\n"
                "1. **Review Queue:** **Assigned to Me** మరియు **All Accessible** క్యూల ద్వారా కొత్తగా వచ్చిన కేసులను చూస్తారు.\n"
                "2. **Claim విధానం:** ఎవరికీ కేటాయించని కేసును క్లెయిమ్ చేసి సమీక్ష ప్రారంభిస్తారు.\n"
                "3. **సాక్ష్యాల తనిఖీ:** అసలు ప్యాకెట్ ఫోటోలు, బౌండింగ్ బాక్స్‌లు, OCR నమ్మక స్కోరు మరియు ఇన్‌స్పెక్టర్ సవరణలను సరిచూస్తారు.\n"
                "4. **తుది నిర్ణయం:** వ్యాఖ్యలు రాసి తనిఖీని **Approve** చేయవచ్చు లేదా లోపాల సవరణ కోసం ఇన్‌స్పెక్టర్‌కు **Return** చేయవచ్చు. ఇవి **Review History** లో నిల్వ ఉంటాయి."
            ),
            "hi": (
                "NYAYA VISION में **Reviewer** इंस्पेक्टर द्वारा भेजे गए मामलों का स्वतंत्र सत्यापन करते हैं:\n\n"
                "1. **Review Queue:** **Assigned to Me** और **All Accessible** सूचियों में लंबित केस देखते हैं।\n"
                "2. **Claim करना:** बिना असाइन हुए केस को Claim करके समीक्षा की जिम्मेदारी लेते हैं।\n"
                "3. **साक्ष्य जांच:** मूल फोटो, बाउंडिंग बॉक्स, OCR कॉन्फिडेंस और इंस्पेक्टर के सुधारों की पुष्टि करते हैं।\n"
                "4. **अंतिम निर्णय:** टिप्पणी दर्ज कर केस को **Approve** करते हैं या सुधार के लिए इंस्पेक्टर को **Return** करते हैं। सभी निर्णय **Review History** में सुरक्षित रहते हैं।"
            ),
            "roman_te": (
                "NYAYA VISION lo **Reviewer** Inspector pampina inspections ni swatantranga verify chestaru:\n\n"
                "1. Review Queue lo **Assigned to Me** mariyu **All Accessible** cases chustaru.\n"
                "2. Unassigned case ni claim chesi Evidence Viewer lo original photos & OCR verify chestaru.\n"
                "3. Comments rasi inspection ni **Approve** chestaru leda correction kosam **Return** chestaru."
            ),
            "roman_hi": (
                "NYAYA VISION mein **Reviewer** Inspector ke submit kiye gaye cases ki swatantra jaanch karte hain:\n\n"
                "1. Review Queue mein **Assigned to Me** aur **All Accessible** cases dekhte hain.\n"
                "2. Unassigned case ko claim karke Evidence Viewer mein photos aur OCR check karte hain.\n"
                "3. Comments likhkar case ko **Approve** karte hain ya sudhar ke liye **Return** karte hain."
            ),
        },
        simple_responses={
            "en": "A **Reviewer** audits submitted inspection photos, OCR results, and rule findings, then **Approves** or **Returns** them with comments.",
            "te": "**Reviewer** సమర్పించిన తనిఖీ ఫోటోలు మరియు OCR వివరాలను స్వతంత్రంగా తనిఖీ చేసి, **Approve** లేదా **Return** చేస్తారు.",
            "hi": "**Reviewer** जमा किए गए केस की फोटो, OCR और नियमों की स्वतंत्र जांच करके उसे **Approve** या **Return** करते हैं।",
            "roman_te": "**Reviewer** submitted inspection photos & OCR check chesi **Approve** leda **Return** chestaru.",
            "roman_hi": "**Reviewer** submit kiye gaye inspection photos aur OCR check karke **Approve** ya **Return** karte hain.",
        },
    ),
    KnowledgeTopic(
        topic_id="viewer_role",
        keywords=(
            "viewer role", "what can a viewer do", "consumer role", "nyaya sahayak",
            "వీక్షకుల పాత్ర", "వినియోగదారు", "న్యాయ సహాయక్",
            "व्यूअर की भूमिका", "उपभोक्ता", "न्याय सहायक",
        ),
        rule_ids=(),
        responses={
            "en": (
                "The **Viewer (Consumer)** role gives access to **NYAYA SAHAYAK**—an interactive assistant for understanding packaged commodity labels:\n\n"
                "- Ask questions in **Telugu, English, or Hindi** by typing or using controlled voice input.\n"
                "- Upload Front, Back, or Side product photos directly in chat to see which mandatory declarations OCR can detect or where evidence is unclear.\n"
                "- Understand MRP rules, net quantity, consumer care rights, and how to report overcharging.\n\n"
                "_Consumer chats are private to your account and never alter Inspector/Reviewer inspection records._"
            ),
            "te": (
                "**Viewer (వినియోగదారు)** పాత్రలో మీరు **NYAYA SAHAYAK** సహాయకుడిని ఉపయోగించవచ్చు:\n\n"
                "- **తెలుగు, ఇంగ్లీష్ లేదా హిందీ**లో టైప్ చేసి లేదా వాయిస్ ద్వారా ప్యాకేజీ లేబుల్స్ గురించి అడగవచ్చు.\n"
                "- ప్యాకెట్ Front, Back, Side ఫోటోలను అప్‌లోడ్ చేసి MRP, బరువు, తయారీదారు వివరాలు కనిపిస్తున్నాయో లేదో చూడవచ్చు.\n"
                "- MRP కంటే ఎక్కువ ధర అడిగితే ఎక్కడ ఫిర్యాదు చేయాలో తెలుసుకోవచ్చు.\n\n"
                "_మీ చాట్ చరిత్ర మీ ఖాతాకు మాత్రమే పరిమితం._"
            ),
            "hi": (
                "**Viewer (उपभोक्ता)** भूमिका में आप **NYAYA SAHAYAK** का उपयोग कर सकते हैं:\n\n"
                "- **हिन्दी, अंग्रेज़ी या तेलुगु** में टाइप करके या बोलकर पैकेज्ड उत्पाद लेबल की जानकारी पूछें।\n"
                "- पैकेट की Front, Back या Side फोटो अपलोड करके देखें कि MRP, वजन और निर्माता विवरण स्पष्ट हैं या नहीं।\n"
                "- अधिक कीमत वसूली और उपभोक्ता शिकायत हेल्पलाइन की जानकारी पाएं।\n\n"
                "_आपकी चैट केवल आपके खाते तक निजी रहती है।_"
            ),
            "roman_te": (
                "**Viewer** role lo meeru **NYAYA SAHAYAK** assistant ni use cheyyachu: Telugu, English leda Hindi lo questions adagavachu, voice tho matladachu, mariyu packet photos upload chesi MRP/Net Quantity details check cheyyachu."
            ),
            "roman_hi": (
                "**Viewer** role mein aap **NYAYA SAHAYAK** assistant ka upyog kar sakte hain: Hindi, English ya Telugu mein sawal pooch sakte hain, voice use kar sakte hain, aur packet photos upload karke declarations check kar sakte hain."
            ),
        },
        simple_responses={
            "en": "Viewers use **NYAYA SAHAYAK** in Telugu, English, or Hindi to ask Legal Metrology questions and check uploaded package label photos privately.",
            "te": "**Viewer** ఖాతాతో మీరు తెలుగు, ఇంగ్లీష్ లేదా హిందీలో **NYAYA SAHAYAK** ద్వారా లేబుల్స్ మరియు నియమాల గురించి తెలుసుకోవచ్చు.",
            "hi": "**Viewer** खाते से आप हिन्दी, अंग्रेज़ी या तेलुगु में **NYAYA SAHAYAK** से लेबल और उपभोक्ता नियम पूछ सकते हैं।",
            "roman_te": "Viewer account tho meeru Telugu, English, Hindi lo NYAYA SAHAYAK ni adugukovachu mariyu packet photos check cheyyachu.",
            "roman_hi": "Viewer account se aap Hindi, English, Telugu mein NYAYA SAHAYAK se pooch sakte hain aur packet photos check kar sakte hain.",
        },
    ),
    KnowledgeTopic(
        topic_id="inspector_vs_reviewer",
        keywords=(
            "difference between inspector and reviewer", "inspector vs reviewer", "compare inspector reviewer",
            "ఇన్‌స్పెక్టర్ మరియు రివ్యూయర్ తేడా", "ఇన్‌స్పెక్టర్ వర్సెస్ రివ్యూయర్",
            "इंस्पेक्टर और रिव्यूअर में अंतर", "इंस्पेक्टर बनाम रिव्यूअर",
        ),
        rule_ids=(),
        responses={
            "en": (
                "**Inspector vs. Reviewer — Key Differences:**\n\n"
                "| Aspect | Field Inspector | Reviewer |\n"
                "|---|---|---|\n"
                "| **Primary Task** | Uploads product photos, reviews OCR output, fixes misreads, submits case | Claims submitted cases, audits images & OCR evidence |\n"
                "| **Decision Power** | Cannot approve own or any inspection | Approves verified cases or Returns them for correction |\n"
                "| **Scanning** | Runs Single Product & Batch scans | Cannot create official inspection scans |\n"
                "| **Audit & History** | Handles reopened/returned fixes & exports reports | Records final Approve/Return decisions in Review History |\n\n"
                "For independent verification, creator self-approval is strictly blocked (`HTTP 403`)."
            ),
            "te": (
                "**Inspector మరియు Reviewer మధ్య తేడాలు:**\n\n"
                "- **Field Inspector:** ప్యాకెట్ ఫోటోలు అప్‌లోడ్ చేయడం, OCR చదివిన వివరాలను సరిచూసి అవసరమైతే సవరించడం, గమనికలు జోడించడం మరియు తనిఖీని సమర్పించడం చేస్తారు.\n"
                "- **Reviewer:** సమర్పించిన కేసులను **Review Queue** లో క్లెయిమ్ చేసి, అసలు ఫోటోలు మరియు నిబంధనల ఫలితాలను స్వతంత్రంగా పరిశీలించి **Approve** లేదా **Return** చేస్తారు.\n\n"
                "నిష్పక్షపాత తనిఖీ కోసం ఒకే వ్యక్తి తనిఖీని సృష్టించి తానే అప్రూవ్ చేయడం సాధ్యం కాదు."
            ),
            "hi": (
                "**Inspector और Reviewer में मुख्य अंतर:**\n\n"
                "- **Field Inspector:** पैकेट की फोटो अपलोड करते हैं, OCR विवरण जांचकर सुधार दर्ज करते हैं और केस समीक्षा के लिए भेजते हैं।\n"
                "- **Reviewer:** सबमिट किए गए केस को **Review Queue** से Claim करके मूल फोटो, साक्ष्य और नियमों की स्वतंत्र जांच कर **Approve** या **Return** करते हैं।\n\n"
                "निष्पक्षता के लिए, जांच बनाने वाला व्यक्ति स्वयं उसे Approve नहीं कर सकता।"
            ),
            "roman_te": (
                "**Inspector vs Reviewer:**\n"
                "- **Inspector:** Packet photos upload chestaru, OCR results check & correct chesi submit chestaru.\n"
                "- **Reviewer:** Submitted cases ni claim chesi evidence & rules check chesi **Approve** leda **Return** chestaru. Creator self-approval system lo block chesaru."
            ),
            "roman_hi": (
                "**Inspector vs Reviewer:**\n"
                "- **Inspector:** Packet photos upload karte hain, OCR check aur correct karke submit karte hain.\n"
                "- **Reviewer:** Submitted cases claim karke evidence aur rules verify karke **Approve** ya **Return** karte hain. Creator self-approval blocked hai."
            ),
        },
        simple_responses={
            "en": "**Inspectors** scan packages, fix OCR misreads, and submit inspections. **Reviewers** independently verify the evidence and approve or return them.",
            "te": "**Inspectors** స్కాన్ చేసి సమర్పిస్తారు; **Reviewers** ఆ సాక్ష్యాలను స్వతంత్రంగా తనిఖీ చేసి Approve లేదా Return చేస్తారు.",
            "hi": "**Inspectors** स्कैन और जमा करते हैं, जबकि **Reviewers** स्वतंत्र जांच करके Approve या Return करते हैं।",
            "roman_te": "**Inspectors** scan chesi submit chestaru; **Reviewers** verify chesi Approve leda Return chestaru.",
            "roman_hi": "**Inspectors** scan karke submit karte hain; **Reviewers** verify karke Approve ya Return karte hain.",
        },
    ),
    KnowledgeTopic(
        topic_id="supported_categories",
        keywords=(
            "supported categories", "which categories", "product categories", "food categories",
            "biscuits", "bakery", "chips", "snacks", "cereals", "grains", "packaged drinking water",
            "edible oils", "non-food", "non food", "soap", "shampoo", "cosmetics", "toothpaste",
            "detergent", "electronics", "stationery", "dairy", "chocolates", "can i inspect",
            "ఏ వర్గాలు", "ఆహార వర్గాలు", "సబ్బు", "షాంపూ",
            "कौन सी श्रेणियां", "खाद्य श्रेणियां", "साबुन", "शैंपू", "गैर-खाद्य",
        ),
        rule_ids=("LM-PCR-R3-SCOPE", "LM-PCR-R6-1A", "LM-PCR-R6-1D", "LM-PCR-R6-1DA", "LM-PCR-R6-11"),
        responses={
            "en": (
                "**Supported Packaged Product Categories in NYAYA VISION:**\n\n"
                "Automated inspection, category dropdowns, and screening currently support **five packaged food categories only**:\n"
                "1. **Biscuits & Bakery** *(e.g., glucose biscuits, cookies, rusk)*\n"
                "2. **Chips & Snacks** *(e.g., potato chips, bhujia, namkeen)*\n"
                "3. **Cereals & Grains** *(e.g., atta, rice, oats, pulses)*\n"
                "4. **Packaged Drinking Water** *(e.g., 500 ml / 1 L bottles)*\n"
                "5. **Edible Oils** *(e.g., sunflower oil, mustard oil pouches/bottles)*\n\n"
                "**Non-Food Categories (Not Active):**\n"
                "Items such as soaps, shampoos, cosmetics, toothpaste, detergents, electronics, stationery, clothing, hardware, dairy products, and chocolates are **not active** in automated inspection right now. I can still explain general Legal Metrology rules for them, while clearly separating general information from what NYAYA VISION actively inspects."
            ),
            "te": (
                "**NYAYA VISION లో ప్రస్తుతం మద్దతు ఉన్న 5 ఆహార ఉత్పత్తి వర్గాలు:**\n\n"
                "ప్రస్తుతం ఆటోమేటెడ్ ప్యాకెట్ తనిఖీ కేవలం **ఈ 5 ఆహార వర్గాలకు మాత్రమే** అందుబాటులో ఉంది:\n"
                "1. **Biscuits & Bakery** *(బిస్కెట్లు, కుకీలు, రస్క్)*\n"
                "2. **Chips & Snacks** *(చిప్స్, నమ్‌కీన్, భుజియా)*\n"
                "3. **Cereals & Grains** *(ఆటా, బియ్యం, ఓట్స్, ధాన్యాలు)*\n"
                "4. **Packaged Drinking Water** *(ప్యాకేజ్డ్ తాగునీటి బాటిల్స్)*\n"
                "5. **Edible Oils** *(వంట నూనె ప్యాకెట్లు / బాటిల్స్)*\n\n"
                "**నాన్-ఫుడ్ వర్గాలు:** సబ్బులు, షాంపూ, కాస్మెటిక్స్, టూత్‌పేస్ట్, డిటర్జెంట్లు, ఎలక్ట్రానిక్స్, స్టేషనరీ, డైరీ లేదా చాక్లెట్లు వంటివి ప్రస్తుతం ఆటోమేటెడ్ తనిఖీలో యాక్టివ్‌గా లేవు. వాటికి సంబంధించిన సాధారణ Legal Metrology నిబంధనల గురించి మాత్రం మీరు అడగవచ్చు."
            ),
            "hi": (
                "**NYAYA VISION में वर्तमान समर्थित उत्पाद श्रेणियां:**\n\n"
                "वर्तमान में स्वचालित पैकेट जांच केवल **इन 5 खाद्य श्रेणियों** के लिए सक्रिय है:\n"
                "1. **Biscuits & Bakery** *(बिस्किट, कुकीज़, रस्क)*\n"
                "2. **Chips & Snacks** *(चिप्स, नमकीन, भुजिया)*\n"
                "3. **Cereals & Grains** *(आटा, चावल, ओट्स, दालें)*\n"
                "4. **Packaged Drinking Water** *(पैकेज्ड पीने का पानी)*\n"
                "5. **Edible Oils** *(खाद्य तेल)*\n\n"
                "**गैर-खाद्य और अन्य श्रेणियां:** साबुन, शैंपू, कॉस्मेटिक्स, टूथपेस्ट, डिटर्जेंट, इलेक्ट्रॉनिक्स, स्टेशनरी, डेयरी और चॉकलेट अभी स्वचालित जांच में सक्रिय नहीं हैं। हालांकि, मैं उनके लिए सामान्य Legal Metrology नियम जरूर समझा सकता हूँ।"
            ),
            "roman_te": (
                "**NYAYA VISION lo prastutam ee 5 food categories maatrame support chestunnayi:**\n"
                "1. **Biscuits & Bakery**\n"
                "2. **Chips & Snacks**\n"
                "3. **Cereals & Grains**\n"
                "4. **Packaged Drinking Water**\n"
                "5. **Edible Oils**\n\n"
                "Soap, shampoo, cosmetics, toothpaste, electronics, dairy lanti non-food / itara categories prastutam active ga levu (avi general information varaku maatrame explain cheyyagalanu)."
            ),
            "roman_hi": (
                "**NYAYA VISION mein abhi sirf yeh 5 food categories active hain:**\n"
                "1. **Biscuits & Bakery**\n"
                "2. **Chips & Snacks**\n"
                "3. **Cereals & Grains**\n"
                "4. **Packaged Drinking Water**\n"
                "5. **Edible Oils**\n\n"
                "Soap, shampoo, cosmetics, detergents, electronics, dairy ya chocolates abhi automated inspection mein active nahi hain."
            ),
        },
        simple_responses={
            "en": "NYAYA VISION currently inspects **five food categories only**: **Biscuits & Bakery**, **Chips & Snacks**, **Cereals & Grains**, **Packaged Drinking Water**, and **Edible Oils**. Non-food items like soap or cosmetics are not active.",
            "te": "ప్రస్తుతం NYAYA VISION కేవలం **5 ఆహార వర్గాలను** (Biscuits & Bakery, Chips & Snacks, Cereals & Grains, Packaged Drinking Water, Edible Oils) మాత్రమే తనిఖీ చేస్తుంది. సబ్బులు, కాస్మెటిక్స్ యాక్టివ్‌గా లేవు.",
            "hi": "NYAYA VISION अभी केवल **5 खाद्य श्रेणियों** (Biscuits & Bakery, Chips & Snacks, Cereals & Grains, Packaged Drinking Water, Edible Oils) का समर्थन करता है। साबुन या कॉस्मेटिक्स सक्रिय नहीं हैं।",
            "roman_te": "NYAYA VISION prastutam 5 food categories (Biscuits & Bakery, Chips & Snacks, Cereals & Grains, Packaged Drinking Water, Edible Oils) maatrame support chestundi.",
            "roman_hi": "NYAYA VISION abhi sirf 5 food categories (Biscuits & Bakery, Chips & Snacks, Cereals & Grains, Packaged Drinking Water, Edible Oils) support karta hai.",
        },
    ),
    KnowledgeTopic(
        topic_id="mrp",
        keywords=(
            "mrp", "maximum retail price", "retail sale price", "inclusive of all taxes",
            "ఎమ్ఆర్పి", "ఎంఆర్పి", "గరిష్ట చిల్లర ధర", "పన్నులతో", "mrp ante enti",
            "एमआरपी", "अधिकतम खुदरा मूल्य", "कीमत", "दाम", "mrp ka matlab",
        ),
        rule_ids=("LM-PCR-R6-1E",),
        responses={
            "en": (
                "**MRP (Maximum Retail Price)** is the highest price a seller can legally charge a consumer for a pre-packaged product (**Rule 6(1)(e)** of the Legal Metrology Rules, 2011).\n\n"
                "**What this means for consumers:**\n"
                "- **Taxes Included:** MRP must state **\"inclusive of all taxes\"** (`incl. of all taxes`), so GST is already built in—a shopkeeper cannot charge GST extra on top of MRP.\n"
                "- **Clear Indian Currency:** It must be clearly printed using `₹`, `Rs.`, or `INR`.\n"
                "- **Example:** If a biscuit packet prints **`MRP ₹20.00 (Incl. of all taxes)`**, ₹20 is the absolute ceiling price you pay.\n\n"
                "**How NYAYA VISION checks MRP:**\n"
                "Our OCR extracts the price and tax phrase from your uploaded package photos. If `'inclusive of all taxes'` is missing or blurry, NYAYA VISION flags it as a preliminary screening alert (`Potential Issue` or `Evidence Insufficient`) for human verification—it never declares a product illegal from OCR alone."
            ),
            "te": (
                "**MRP (Maximum Retail Price)** అంటే ఒక ప్యాకేజ్డ్ వస్తువుకు దుకాణదారుడు వినియోగదారుని నుండి వసూలు చేయగల గరిష్ట ధర (**Rule 6(1)(e)**).\n\n"
                "**వినియోగదారులకు దీని అర్థం ఏమిటి?**\n"
                "- **అన్ని పన్నులు కలిపి ఉంటాయి:** ప్యాకెట్ పై **\"inclusive of all taxes\"** అని ఉండాలి. అంటే GST సహా అన్ని పన్నులు MRP లోనే కలిసి ఉంటాయి; షాపు వారు అదనంగా రూపాయి కూడా తీసుకోకూడదు.\n"
                "- **భారతీయ కరెన్సీ:** ధర `₹`, `Rs.`, లేదా `INR` లో స్పష్టంగా ముద్రించాలి.\n"
                "- **ఉదాహరణ:** ఒక బిస్కెట్ ప్యాకెట్ పై **`MRP ₹20.00 (Incl. of all taxes)`** అని ఉంటే, మీరు చెల్లించాల్సిన గరిష్ట ధర ₹20 మాత్రమే.\n\n"
                "**NYAYA VISION MRP ని ఎలా గుర్తిస్తుంది?**\n"
                "మీరు అప్‌లోడ్ చేసిన ప్యాకెట్ ఫోటోలోని OCR ద్వారా ధర మరియు `'inclusive of all taxes'` వాక్యాన్ని సిస్టమ్ చదువుతుంది. ఒకవేళ ఆ వాక్యం లేకపోయినా లేదా ఫోటో మసకగా ఉన్నా తుది తనిఖీ కోసం సూచన చూపుతుంది."
            ),
            "hi": (
                "**MRP (Maximum Retail Price)** वह अधिकतम कीमत है जो कोई दुकानदार किसी पैकेज्ड उत्पाद के लिए ग्राहक से ले सकता है (**Rule 6(1)(e)**)।\n\n"
                "**उपभोक्ता के लिए इसका क्या मतलब है?**\n"
                "- **सभी कर शामिल होते हैं:** लेबल पर **\"inclusive of all taxes\"** लिखा होना चाहिए। इसका मतलब है कि GST पहले से जुड़ा है—दुकानदार MRP से ऊपर अतिरिक्त टैक्स या कूलिंग चार्ज नहीं ले सकता।\n"
                "- **भारतीय मुद्रा:** कीमत `₹`, `Rs.` या `INR` में स्पष्ट छपी होनी चाहिए।\n"
                "- **उदाहरण:** यदि बिस्किट के पैकेट पर **`MRP ₹20.00 (Incl. of all taxes)`** लिखा है, तो आपको अधिकतम ₹20 ही देने हैं।\n\n"
                "**NYAYA VISION इसे कैसे जांचता है?**\n"
                "अपलोड की गई पैकेट फोटो से OCR मूल्य और कर विवरण पढ़ता है। यदि टेक्स्ट धुंधला हो या `'inclusive of all taxes'` न दिखे, तो वह मानव सत्यापन के लिए प्रारंभिक चेतावनी दिखाता है।"
            ),
            "roman_te": (
                "**MRP (Maximum Retail Price)** ante oka packaged product ku shopkeeper consumer nundi teesukogaligina garista (maximum) dhara (**Rule 6(1)(e)**).\n\n"
                "**Consumer ki idi ela upayogapadutundi?**\n"
                "- MRP pakkana **\"inclusive of all taxes\"** ani undali — ante GST antha aa price lo kalisi untundi. Shopkeeper MRP paina extra charge cheyyakudadu.\n"
                "- **Example:** Oka biscuit packet paina `MRP ₹20.00 (Incl. of all taxes)` ani unte, meeru pay cheyyalsina final price ₹20 maatrame.\n\n"
                "**NYAYA VISION ela check chestundi?**\n"
                "Meeru upload chesina packet photos nundi OCR MRP mariyu tax line ni detect chesi clear ga chupistundi."
            ),
            "roman_hi": (
                "**MRP (Maximum Retail Price)** ka matlab hai woh adhiktam keemat jo shopkeeper kisi packaged product par customer se le sakta hai (**Rule 6(1)(e)**).\n\n"
                "**Customer ke liye iska matlab:**\n"
                "- Packet par **\"inclusive of all taxes\"** likha hona zaroori hai — matlab GST iske andar shamil hai, aur shopkeeper extra tax nahi mang sakta.\n"
                "- **Example:** Agar biscuit packet par `MRP ₹20.00 (Incl. of all taxes)` likha hai, toh aap ₹20 se zyada nahi denge.\n\n"
                "**NYAYA VISION ise kaise pakadta hai?**\n"
                "Aapki upload ki gayi photo se OCR MRP aur tax line ko extract karke screen par dikhata hai."
            ),
        },
        simple_responses={
            "en": "**MRP** is the highest legal price printed on a packet (for example, `₹20 Incl. of all taxes`). Since all taxes are included, no seller can charge extra over MRP.",
            "te": "**MRP** అంటే ప్యాకెట్ పై ఉన్న గరిష్ట ధర (ఉదా: `₹20 Incl. of all taxes`). ఇందులోనే పన్నులన్నీ ఉంటాయి కాబట్టి అదనంగా వసూలు చేయకూడదు.",
            "hi": "**MRP** पैकेट पर छपी अधिकतम कीमत है (जैसे `₹20 Incl. of all taxes`)। इसमें सभी कर शामिल होते हैं, इसलिए दुकानदार इससे अधिक पैसे नहीं ले सकता।",
            "roman_te": "**MRP** ante packet paina unna maximum price (udaharana: `₹20 Incl. of all taxes`). Deeni paina shopkeeper extra charge cheyyakudadu.",
            "roman_hi": "**MRP** packet par likhi adhiktam keemat hai (jaise `₹20 Incl. of all taxes`). Isse zyada paise dukandar nahi le sakta.",
        },
    ),
    KnowledgeTopic(
        topic_id="mrp_overcharge",
        keywords=(
            "charges more", "charge more", "overcharge", "above mrp", "more than mrp", "extra price",
            "incorrect mrp", "consumer rights", "complain", "complaint", "helpline", "shopkeeper",
            "ఎక్కువ ధర", "ఎక్కువ డబ్బులు", "ఎంఆర్పి కంటే ఎక్కువ", "ఫిర్యాదు", "వినియోగదారుల హక్కులు", "షాపు",
            "ज्यादा पैसे", "अधिक कीमत", "एमआरपी से ज्यादा", "दुकानदार", "शिकायत", "उपभोक्ता अधिकार",
        ),
        rule_ids=("LM-PCR-R6-1E",),
        responses={
            "en": (
                "**A seller cannot legally charge more than the printed MRP** on any packaged commodity—not even as a cooling charge, carry fee on the item, or extra GST (Sections 18 & 36, Legal Metrology Act, 2009).\n\n"
                "**Steps you can take as a consumer:**\n"
                "1. **Keep Proof:** Save the printed bill/UPI payment screenshot and take a clear photo of the packet showing the MRP.\n"
                "2. **National Consumer Helpline (NCH):** Call **1915** or toll-free **1800-11-4000**, or submit a complaint at `consumerhelpline.gov.in`.\n"
                "3. **Legal Metrology Office:** Report MRP tampering or overcharging to your District/State Legal Metrology department.\n"
                "4. **e-Daakhil:** File a formal consumer complaint online at `edaakhil.nic.in`."
            ),
            "te": (
                "**దుకాణదారుడు ప్యాకెట్ పై ఉన్న MRP కంటే ఒక్క రూపాయి కూడా ఎక్కువ వసూలు చేయకూడదు** (కూలింగ్ చార్జ్ లేదా GST పేరుతో అదనపు ధర తీసుకోవడం Legal Metrology Act, 2009 ప్రకారం చట్టవిరుద్ధం).\n\n"
                "**మీరు తీసుకోవాల్సిన చర్యలు:**\n"
                "1. **సాక్ష్యం భద్రపరచండి:** కొనుగోలు బిల్లు లేదా UPI చెల్లింపు స్క్రీన్‌షాట్ మరియు MRP కనిపించేలా ప్యాకెట్ ఫోటో తీసుకోండి.\n"
                "2. **National Consumer Helpline:** **1915** లేదా **1800-11-4000** కు కాల్ చేయండి లేదా `consumerhelpline.gov.in` లో ఫిర్యాదు నమోదు చేయండి.\n"
                "3. **రాష్ట్ర లీగల్ మెట్రాలజీ శాఖ:** మీ జిల్లా Legal Metrology అధికారికి సమాచారం ఇవ్వండి.\n"
                "4. **e-Daakhil:** పరిహారం కోసం `edaakhil.nic.in` లో ఆన్‌లైన్ ఫిర్యాదు దాఖలు చేయవచ్చు."
            ),
            "hi": (
                "**कोई भी दुकानदार पैकेट पर छपे MRP से अधिक कीमत नहीं ले सकता**—अलग से कूलिंग चार्ज या अतिरिक्त GST मांगना Legal Metrology Act, 2009 के तहत गैरकानूनी है।\n\n"
                "**उपभोक्ता के रूप में आप ये कदम उठा सकते हैं:**\n"
                "1. **सबूत रखें:** बिल या UPI भुगतान का स्क्रीनशॉट और MRP दिखाती पैकेट की साफ फोटो सुरक्षित रखें।\n"
                "2. **National Consumer Helpline:** **1915** या टोल-फ्री **1800-11-4000** पर कॉल करें, या `consumerhelpline.gov.in` पर शिकायत दर्ज करें।\n"
                "3. **विधिक माप विज्ञान विभाग:** अपने जिले के Legal Metrology अधिकारी को सूचना दें।\n"
                "4. **e-Daakhil:** मुआवजे व रिफंड के लिए `edaakhil.nic.in` पर ऑनलाइन शिकायत दर्ज करें।"
            ),
            "roman_te": (
                "**Shopkeeper printed MRP kante okka rupayi kuda ekkuva teesukokudadu** (cooling charge leda extra GST adagadam legal ga tappu).\n\n"
                "**Meeru em cheyyali:**\n"
                "1. Bill / UPI screenshot mariyu MRP kanipinche packet photo save cheyyandi.\n"
                "2. **National Consumer Helpline:** **1915** leda **1800-11-4000** ki call cheyyandi (`consumerhelpline.gov.in`).\n"
                "3. District Legal Metrology office leda `edaakhil.nic.in` lo complaint cheyyavachu."
            ),
            "roman_hi": (
                "**Dukandar packet par likhe MRP se ek rupya bhi zyada nahi le sakta** (alag se cooling charge ya GST mangna kanoonan galat hai).\n\n"
                "**Aap kya kar sakte hain:**\n"
                "1. Bill / UPI payment screenshot aur MRP dikhne wali packet photo sambhal kar rakhein.\n"
                "2. **National Consumer Helpline:** **1915** ya **1800-11-4000** par call karein (`consumerhelpline.gov.in`).\n"
                "3. District Legal Metrology office ya `edaakhil.nic.in` par shikayat darj karein."
            ),
        },
        simple_responses={
            "en": "Charging above printed MRP is illegal. Keep the receipt and packet photo, then report it to the **National Consumer Helpline (1915 / 1800-11-4000)**.",
            "te": "MRP కంటే ఎక్కువ వసూలు చేయడం చట్టవిరుద్ధం. బిల్లు, ఫోటోతో **1915 / 1800-11-4000** కు ఫిర్యాదు చేయండి.",
            "hi": "MRP से अधिक पैसे लेना गैरकानूनी है। बिल और पैकेट फोटो के साथ **1915 / 1800-11-4000** पर शिकायत करें।",
            "roman_te": "MRP kante ekkuva charge cheyyadam tappu. Bill mariyu photo tho **1915 / 1800-11-4000** ki complain cheyyandi.",
            "roman_hi": "MRP se zyada paise lena galat hai. Bill aur photo ke sath **1915 / 1800-11-4000** par complaint karein.",
        },
    ),
    KnowledgeTopic(
        topic_id="net_quantity",
        keywords=(
            "net quantity", "net weight", "when packed", "approx", "weight", "volume", "units",
            "నికర పరిమాణం", "నికర బరువు", "బరువు", "net quantity ela",
            "शुद्ध मात्रा", "नेट क्वांटिटी", "वजन", "मात्रा",
        ),
        rule_ids=("LM-PCR-R6-1C",),
        responses={
            "en": (
                "**Net Quantity** declares the exact weight, volume, or count of the product *inside* the package excluding the wrapper or bottle (**Rule 6(1)(c)** & **Rule 11**).\n\n"
                "**How to check a package label:**\n"
                "1. **Standard Units:** Must be stated clearly in metric units (`g`, `kg`, `ml`, `l`) or piece count (`N`, `units`)—for example, **`Net Weight: 250 g`** on a biscuit pack or **`Net Volume: 1 L`** on an edible oil pouch.\n"
                "2. **No Vague Phrases:** Words like **`\"when packed\"`** or **`\"approx.\"`** are prohibited so buyers receive the full declared quantity.\n"
                "3. **Contrast & Visibility:** The quantity numbers should stand out clearly against the package background.\n\n"
                "**In NYAYA VISION:** OCR searches Front, Back, and Side labels for standard units, compares values if printed on multiple sides, and flags conflicting weights or prohibited qualifiers for inspection."
            ),
            "te": (
                "**Net Quantity (నికర పరిమాణం)** అంటే ప్యాకెట్ కవర్ బరువు కాకుండా లోపల ఉన్న అసలు వస్తువు ఖచ్చితమైన బరువు, పరిమాణం లేదా సంఖ్య (**Rule 6(1)(c)** & **Rule 11**).\n\n"
                "**ప్యాకెట్ పై దీనిని ఎలా తనిఖీ చేయాలి?**\n"
                "1. **ప్రామాణిక కొలతలు:** తప్పనిసరిగా మెట్రిక్ యూనిట్లలో (`g`, `kg`, `ml`, `l`) లేదా సంఖ్యలో (`units`, `N`) ముద్రించాలి—ఉదాహరణకు **`Net Weight: 250 g`** లేదా **`Net Volume: 1 L`**.\n"
                "2. **అస్పష్ట పదాలు ఉండకూడదు:** **`\"when packed\"`** లేదా **`\"approx.\"`** వంటి పదాలు వాడటం నిషేధం.\n"
                "3. **స్పష్టత:** బరువు అంకెలు ప్యాకెట్ రంగుతో కలిసిపోకుండా స్పష్టంగా కనిపించాలి.\n\n"
                "**NYAYA VISION లో తనిఖీ:** ఫ్రంట్ మరియు బ్యాక్ ఫోటోల నుండి OCR నికర పరిమాణాన్ని చదివి, రెండు వైపులా వేరువేరు బరువులు ఉన్నాయా లేదా అస్పష్ట పదాలు ఉన్నాయా అని పరిశీలిస్తుంది."
            ),
            "hi": (
                "**Net Quantity (शुद्ध मात्रा)** का अर्थ रैपर या पैकेजिंग को छोड़कर अंदर मौजूद वास्तविक सामान का सटीक वजन, आयतन या संख्या है (**Rule 6(1)(c)** व **Rule 11**)।\n\n"
                "**लेबल पर इसकी जांच कैसे करें?**\n"
                "1. **मानक इकाइयां:** यह मीट्रिक इकाइयों (`g`, `kg`, `ml`, `l`) या गिनती (`N`, `units`) में होना चाहिए—जैसे बिस्किट पर **`Net Weight: 250 g`** या तेल पर **`Net Volume: 1 L`**।\n"
                "2. **अस्पष्ट शब्दों पर रोक:** **`\"when packed\"`** या **`\"approx.\"`** लिखना नियमों के विरुद्ध है।\n"
                "3. **स्पष्ट कंट्रास्ट:** वजन के अंक पैकेट के बैकग्राउंड से साफ दिखने चाहिए।\n\n"
                "**NYAYA VISION में जांच:** OCR फ्रंट, बैक और साइड फोटो से वजन पढ़ता है और दोनों तरफ अलग वजन होने या अस्पष्ट शब्द दिखने पर अलर्ट दिखाता है।"
            ),
            "roman_te": (
                "**Net Quantity** ante packet wrapper kakunda lopala unna asalu item exact weight, volume, leda count (**Rule 6(1)(c)**).\n\n"
                "**Ela check cheyyali:**\n"
                "1. Standard units (`g`, `kg`, `ml`, `l`, leda count) lo undali — example: `Net Weight: 250 g`.\n"
                "2. `when packed` leda `approx.` lanti words undakudadu.\n"
                "3. NYAYA VISION front & back photos lo weights mismatch unnaya leda OCR tho check chestundi."
            ),
            "roman_hi": (
                "**Net Quantity** ka matlab wrapper chhodkar packet ke andar maujood asli saman ka sahi wazan ya matra hai (**Rule 6(1)(c)**).\n\n"
                "**Kaise check karein:**\n"
                "1. Standard units (`g`, `kg`, `ml`, `l` ya count) mein likha ho — jaise `Net Weight: 250 g`.\n"
                "2. `when packed` ya `approx.` jaise shabd nahi hone chahiye.\n"
                "3. NYAYA VISION front aur back photo se wazan compare karke check karta hai."
            ),
        },
        simple_responses={
            "en": "**Net Quantity** shows the actual weight or volume inside the packet (e.g., `250 g`, `1 L`), excluding packaging, without vague words like `'when packed'`.",
            "te": "**Net Quantity** అనేది కవర్ కాకుండా లోపల ఉన్న అసలు వస్తువు బరువు లేదా కొలత (ఉదా: `250 g`, `1 L`).",
            "hi": "**Net Quantity** पैकेट के अंदर मौजूद सामान का असली वजन या मात्रा है (जैसे `250 g`, `1 L`), बिना `'when packed'` जैसे शब्दों के।",
            "roman_te": "**Net Quantity** ante cover kakunda lopala unna asalu product weight (`250 g`, `1 L`). Deenilo 'when packed' lanti words undakudadu.",
            "roman_hi": "**Net Quantity** wrapper ke bina andar ke saman ka asli wazan hai (`250 g`, `1 L`).",
        },
    ),
    KnowledgeTopic(
        topic_id="manufacturer_details",
        keywords=(
            "manufacturer", "packer", "importer", "does not display manufacturer", "missing manufacturer",
            "pin code", "address", "explanation iii", "evaru tayaru", "kahan bana",
            "తయారీదారు", "చిరునామా", "ప్యాకర్", "దిగుమతిదారు",
            "निर्माता", "पता", "पैकर", "आयातक",
        ),
        rule_ids=("LM-PCR-R6-1A",),
        responses={
            "en": (
                "**Manufacturer / Packer / Importer Details** tell consumers who made or packed the commodity and where they can be contacted (**Rule 6(1)(a)** read with **Rule 10(1) Explanation 1**).\n\n"
                "**What a compliant label normally includes:**\n"
                "- **Company Name & Full Postal Address:** Street/locality, city, State, and **6-digit Indian PIN code** (for example, `Mfd by: ABC Foods Pvt. Ltd., Jaipur - 302020`). If packed or marketed by another company, that entity's address is also printed.\n"
                "- **Food Package Distinction:** Under **Rule 6(1)(a) Explanation III**, packaged food articles follow **FSSAI Act, 2006** address/licensing rules alongside Legal Metrology.\n\n"
                "**Why it matters:** Without manufacturer details or a PIN code, consumers cannot trace defective goods or recall batches, so NYAYA VISION highlights missing addresses/PINs for manual verification."
            ),
            "te": (
                "**తయారీదారు / ప్యాకర్ / దిగుమతిదారు వివరాలు** అంటే ఆ వస్తువును ఎవరు, ఎక్కడ తయారు లేదా ప్యాక్ చేశారో తెలిపే పూర్తి చిరునామా (**Rule 6(1)(a)** & **Rule 10(1)**).\n\n"
                "**లేబుల్ పై ఏం ఉండాలి?**\n"
                "- **కంపెనీ పేరు & పూర్తి చిరునామా:** వీధి, నగరం, రాష్ట్రం మరియు **6 అంకెల PIN కోడ్** తప్పనిసరిగా ఉండాలి (ఉదా: `Mfd by: ABC Foods Pvt. Ltd., Jaipur - 302020`).\n"
                "- **ఆహార ఉత్పత్తులకు:** `Explanation III` ప్రకారం ఆహార ప్యాకెట్లకు **FSSAI Act, 2006** నియమాలు కూడా వర్తిస్తాయి.\n\n"
                "**ఎందుకు ముఖ్యం?** తయారీదారు చిరునామా లేదా PIN కోడ్ లేకపోతే లోపభూయిష్ట వస్తువులపై ఎవరిని సంప్రదించాలో తెలియదు, కాబట్టి NYAYA VISION ఇవి లేని పక్షంలో తనిఖీ హెచ్చరిక ఇస్తుంది."
            ),
            "hi": (
                "**निर्माता / पैकर / आयातक विवरण** से यह पता चलता है कि उत्पाद किस कंपनी ने और किस स्थान पर बनाया या पैक किया है (**Rule 6(1)(a)** व **Rule 10(1)**)।\n\n"
                "**लेबल पर क्या होना चाहिए?**\n"
                "- **कंपनी का नाम और पूरा डाक पता:** शहर, राज्य और **6-अंकों का PIN कोड** आवश्यक है (उदाहरण: `Mfd by: ABC Foods Pvt. Ltd., Jaipur - 302020`)।\n"
                "- **खाद्य उत्पाद नियम:** `Explanation III` के अनुसार खाद्य पैकेटों पर **FSSAI Act, 2006** के लाइसेंस व पते संबंधी प्रावधान भी लागू होते हैं।\n\n"
                "**यह क्यों जरूरी है?** पता या PIN कोड न होने पर उपभोक्ता कंपनी तक नहीं पहुंच सकते, इसलिए NYAYA VISION इसकी अनुपस्थिति को सत्यापन के लिए चिह्नित करता है।"
            ),
            "roman_te": (
                "**Manufacturer / Packer Details** ante aa packet ni evaru mariyu ekkada tayaru/pack chesaro telipe complete address (**Rule 6(1)(a)**).\n\n"
                "- Company peru, city, state mariyu **6-digit PIN code** spastanga undali (e.g., `Jaipur - 302020`). Food items ki FSSAI licence number kuda untundi.\n"
                "- Address leda PIN code miss ayithe supply-chain traceability undadu, anduke NYAYA VISION danni flag chestundi."
            ),
            "roman_hi": (
                "**Manufacturer / Packer Details** se pata chalta hai ki product kis company ne aur kahan banaya ya pack kiya hai (**Rule 6(1)(a)**).\n\n"
                "- Company ka naam aur **6-digit PIN code** ke sath poora pata chhapa hona chahiye (jaise `Jaipur - 302020`). Food items par FSSAI number bhi hota hai.\n"
                "- Agar address ya PIN missing ho, toh traceability khatam hoti hai aur NYAYA VISION use flag karta hai."
            ),
        },
        simple_responses={
            "en": "Every non-exempt retail packet must print the Manufacturer, Packer, or Importer's name and full postal address with a 6-digit PIN code (food packets follow FSSAI provisions too).",
            "te": "ప్రతి రిటైల్ ప్యాకెట్ పై తయారీదారు/ప్యాకర్ పేరు మరియు 6 అంకెల PIN కోడ్‌తో పూర్తి చిరునామా ఉండాలి.",
            "hi": "हर खुदरा पैकेट पर निर्माता/पैकर का नाम और 6-अंकों के PIN कोड वाला पूरा पता होना जरूरी है।",
            "roman_te": "Prathi packet paina Manufacturer/Packer peru mariyu 6-digit PIN code tho complete address undali.",
            "roman_hi": "Har packet par Manufacturer/Packer ka naam aur 6-digit PIN code ke sath poora pata hona zaroori hai.",
        },
    ),
    KnowledgeTopic(
        topic_id="mfg_and_expiry_dates",
        keywords=(
            "manufacture date", "mfg date", "pkd", "best before", "use by", "expiry", "month and year",
            "difference between best before and expiry", "difference between manufacture",
            "తయారీ తేదీ", "గడువు తేదీ", "బెస్ట్ బిఫోర్",
            "निर्माण तिथि", "बेस्ट बिफोर", "एक्सपायरी", "तारीख",
        ),
        rule_ids=("LM-PCR-R6-1D", "LM-PCR-R6-1DA"),
        responses={
            "en": (
                "**Manufacture Date, Best Before & Use By Dates:**\n\n"
                "- **Month & Year of Manufacture (`Rule 6(1)(d)`):** Shows when the item was made or packed (e.g., `PKD: 10/2026`). For food articles, **FSSAI Act** date-marking rules apply.\n"
                "- **Best Before vs. Use By / Expiry (`Rule 6(1)(da)` & FSSAI):**\n"
                "  - **Best Before** *(e.g., `Best Before 6 months from packaging` on biscuits)* tells how long peak freshness and quality are assured.\n"
                "  - **Use By / Expiry Date** *(critical on perishable foods)* marks the strict date after which the product should not be consumed.\n\n"
                "**In NYAYA VISION:** Stamped inkjet dates are often faint or tilted; our OCR separates Manufacture/Packing dates from Best Before/Use By dates so they are never mixed up."
            ),
            "te": (
                "**తయారీ తేదీ (Manufacture Date), Best Before మరియు Use By తేదీల తేడా:**\n\n"
                "- **తయారీ / ప్యాకింగ్ తేదీ (`Rule 6(1)(d)`):** వస్తువు ఎప్పుడు తయారైందో చూపిస్తుంది (ఉదా: `PKD: 10/2026`). ఆహార వస్తువులకు FSSAI నిబంధనలు వర్తిస్తాయి.\n"
                "- **Best Before vs Use By (గడువు తేదీ) (`Rule 6(1)(da)`):**\n"
                "  - **Best Before** *(ఉదా: బిస్కెట్లపై `Best Before 6 months`)* — ఆ సమయం వరకు రుచి, నాణ్యత బాగుంటాయని అర్థం.\n"
                "  - **Use By / Expiry Date** — ఆ తేదీ తర్వాత ఆహార పదార్థాన్ని వినియోగించకూడదు అని స్పష్టమైన హెచ్చరిక.\n\n"
                "**NYAYA VISION లో:** ఇంక్‌జెట్‌తో ముద్రించిన తేదీలు చిన్నవిగా ఉంటాయి కాబట్టి OCR వాటిని వేరుగా గుర్తించి అవసరమైన చోట మాన్యువల్ పరిశీలనకు సూచిస్తుంది."
            ),
            "hi": (
                "**निर्माण तिथि (Mfg/Pkd Date), Best Before और Use By / Expiry में अंतर:**\n\n"
                "- **निर्माण / पैकिंग माह व वर्ष (`Rule 6(1)(d)`):** बताता है कि उत्पाद कब बना या पैक हुआ (जैसे `PKD: 10/2026`)। खाद्य पदार्थों पर FSSAI नियम भी लागू होते हैं।\n"
                "- **Best Before बनाम Use By (`Rule 6(1)(da)`):**\n"
                "  - **Best Before** *(जैसे बिस्किट पर `Best Before 6 months`)* — तब तक ताजगी और गुणवत्ता उत्तम रहने की अवधि।\n"
                "  - **Use By / Expiry** — उस तारीख के बाद उत्पाद का उपयोग सुरक्षित नहीं माना जाता।\n\n"
                "**NYAYA VISION में:** मुहर से छपी तारीखें धुंधली हो सकती हैं, इसलिए हमारा सिस्टम Mfg Date और Best Before को अलग-अलग पहचानता है।"
            ),
            "roman_te": (
                "**Manufacture Date, Best Before mariyu Use By dates madhya teda:**\n"
                "- **Mfg / Pkd Date:** Packet eppudu tayarayyindo chupistundi (`10/2026`).\n"
                "- **Best Before:** Aa time varaku freshness & quality baguntundi (e.g., biscuits).\n"
                "- **Use By / Expiry:** Aa date tarvata item use cheyyakudadu.\n"
                "NYAYA VISION ee rendu dates ni veru-veruga separate chesi check chestundi."
            ),
            "roman_hi": (
                "**Mfg Date, Best Before aur Use By / Expiry mein antar:**\n"
                "- **Mfg / Pkd Date:** Batata hai ki product kab bana (`10/2026`).\n"
                "- **Best Before:** Tab tak product ki quality aur taste sabse accha rehta hai.\n"
                "- **Use By / Expiry:** Is tarikh ke baad product khana ya use karna surakshit nahi hai.\n"
                "NYAYA VISION in dono dates ko alag-alag pehchan kar verify karta hai."
            ),
        },
        simple_responses={
            "en": "**Manufacture Date** tells when it was packed, **Best Before** shows peak quality duration, and **Use By / Expiry** is the final safety cutoff date.",
            "te": "**Manufacture Date** ఎప్పుడు తయారైందో, **Best Before** నాణ్యత కాలాన్ని, **Use By / Expiry** తుది గడువును చూపిస్తాయి.",
            "hi": "**Manufacture Date** बनने की तारीख बताता है, **Best Before** अच्छी गुणवत्ता की अवधि, और **Use By / Expiry** अंतिम सुरक्षा तारीख है।",
            "roman_te": "**Mfg Date** packet eppudu pack chesaro, **Best Before** freshness period, mariyu **Use By** final limit chupistayi.",
            "roman_hi": "**Mfg Date** pack hone ki tarikh, **Best Before** quality period, aur **Use By** antim suraksha tarikh batati hai.",
        },
    ),
    KnowledgeTopic(
        topic_id="fssai_food_labelling",
        keywords=(
            "fssai", "food safety", "veg symbol", "green dot", "nutrition", "ingredients",
            "allergen", "food labelling", "food label", "food product",
            "ఎఫ్ఎస్ఎస్ఏఐ", "ఆహార లేబుల్", "పదార్థాలు",
            "एफएसएसएआई", "खाद्य लेबल", "सामग्री", "पोषण",
        ),
        rule_ids=("LM-PCR-R6-1A", "LM-PCR-R6-1D", "LM-PCR-R6-1DA", "LM-PCR-R6-4A"),
        responses={
            "en": (
                "**Food Packaging Declarations (Legal Metrology + FSSAI):**\n\n"
                "For packaged foods like biscuits, snacks, grains, water, and edible oils, **Legal Metrology rules work alongside FSSAI (Food Safety and Standards Act, 2006) labelling requirements**:\n"
                "1. **FSSAI Logo & 14-Digit License Number:** Identifies the registered food business operator.\n"
                "2. **Veg / Non-Veg Food Symbol:** Green dot inside a square (vegetarian) or brown triangle inside a square (non-vegetarian)—separate from the Legal Metrology cosmetic dot rule (`Rule 6(4A)(d)`).\n"
                "3. **Ingredients & Nutrition Information:** Listed in descending order of weight along with energy, protein, fats, sugar, and allergen alerts.\n"
                "4. **Legal Metrology Essentials:** Net Quantity, MRP inclusive of taxes, Consumer Care, and Unit Sale Price remain actively checked."
            ),
            "te": (
                "**ఆహార ప్యాకెట్లపై ఉండే ముఖ్య వివరాలు (Legal Metrology + FSSAI):**\n\n"
                "బిస్కెట్లు, చిప్స్, ధాన్యాలు, తాగునీరు, వంట నూనెల వంటి ఆహార వస్తువులపై **Legal Metrology** నియమాలతో పాటు **FSSAI Act, 2006** వివరాలు కూడా ఉంటాయి:\n"
                "1. **FSSAI లోగో & 14-అంకెల లైసెన్స్ నంబర్:** నమోదైన ఆహార సంస్థ గుర్తింపు.\n"
                "2. **శాకాహార / మాంసాహార చిహ్నం:** ఆహార ప్యాకెట్లపై ఆకుపచ్చ చుక్క (Veg) లేదా బ్రౌన్ త్రిభుజం (Non-Veg).\n"
                "3. **పదార్థాలు (Ingredients) & పోషక విలువలు (Nutrition):** తయారీలో వాడిన పదార్థాలు మరియు కేలరీల పట్టిక.\n"
                "4. **Legal Metrology వివరాలు:** Net Quantity, పన్నులతో MRP, Unit Sale Price మరియు Consumer Care వివరాలు."
            ),
            "hi": (
                "**खाद्य पैकेट पर जरूरी घोषणाएं (Legal Metrology + FSSAI):**\n\n"
                "बिस्किट, चिप्स, अनाज, पानी और खाद्य तेल जैसे खाद्य उत्पादों पर **Legal Metrology** के साथ **FSSAI Act, 2006** के लेबल नियम भी लागू होते हैं:\n"
                "1. **FSSAI लोगो और 14-अंकों की लाइसेंस संख्या:** खाद्य व्यवसाय ऑपरेटर की पहचान के लिए।\n"
                "2. **शाकाहारी / मांसाहारी चिह्न:** पैकेट पर हरा बिंदु (Veg) या भूरा त्रिकोण (Non-Veg) चिह्न।\n"
                "3. **सामग्री और पोषण जानकारी:** वजन के घटते क्रम में सामग्री, ऊर्जा, प्रोटीन, फैट व एलर्जी चेतावनी।\n"
                "4. **Legal Metrology अनिवार्य विवरण:** Net Quantity, कर सहित MRP, Unit Sale Price और Consumer Care संपर्क।"
            ),
            "roman_te": (
                "**Food packets paina Legal Metrology + FSSAI rendu rules untayi:**\n"
                "1. **14-digit FSSAI Licence Number & Logo**\n"
                "2. **Green / Brown Veg-NonVeg Food Symbol**\n"
                "3. **Ingredients & Nutritional Information**\n"
                "4. **Legal Metrology:** Net Quantity, MRP (incl. of all taxes), Consumer Care, mariyu Unit Sale Price."
            ),
            "roman_hi": (
                "**Food packets par Legal Metrology + FSSAI dono niyam lagu hote hain:**\n"
                "1. **14-digit FSSAI Licence Number & Logo**\n"
                "2. **Veg / Non-Veg Food Symbol**\n"
                "3. **Ingredients aur Nutrition Information**\n"
                "4. **Legal Metrology:** Net Quantity, MRP (incl. of all taxes), Consumer Care aur Unit Sale Price."
            ),
        },
        simple_responses={
            "en": "Packaged foods follow **FSSAI rules** (14-digit license, ingredients, nutrition, veg/non-veg mark, dates) alongside **Legal Metrology** (Net Quantity, MRP inclusive of taxes, Consumer Care, Unit Sale Price).",
            "te": "ఆహార ప్యాకెట్లపై **FSSAI** వివరాలు (లైసెన్స్ నంబర్, పదార్థాలు, పోషకాలు, గడువు తేదీ) తో పాటు **Legal Metrology** (Net Quantity, MRP, Consumer Care) ఉండాలి.",
            "hi": "खाद्य पैकेट पर **FSSAI** (लाइसेंस नंबर, सामग्री, पोषण, तारीख) के साथ **Legal Metrology** (Net Quantity, MRP, Consumer Care) होना जरूरी है।",
            "roman_te": "Food packets paina FSSAI (licence, ingredients, nutrition) mariyu Legal Metrology (MRP, Net Quantity, Consumer Care) rendu untayi.",
            "roman_hi": "Food packets par FSSAI (licence, ingredients, nutrition) aur Legal Metrology (MRP, Net Quantity, Consumer Care) dono zaroori hain.",
        },
    ),
    KnowledgeTopic(
        topic_id="consumer_care_and_usp_coo",
        keywords=(
            "consumer care", "customer care", "toll free", "unit sale price", "usp", "country of origin",
            "ecommerce", "red dot", "cosmetics", "exemptions", "small pack", "pan masala", "font", "rule 7", "rule 9",
            "కస్టమర్ కేర్", "యూనిట్ సేల్ ప్రైస్", "దేశం", "చిన్న ప్యాక్", "మినహాయింపు", "ఫాంట్",
            "कस्टमर केयर", "यूनिट सेल प्राइस", "देश", "छोटा पैक", "छूट", "फ़ॉन्ट",
        ),
        rule_ids=("LM-PCR-R6-2", "LM-PCR-R6-11", "LM-PCR-R6-1AA", "LM-PCR-R26-EXEMPT", "LM-PCR-R7-FONT", "LM-PCR-R9-LEGIBILITY"),
        responses={
            "en": (
                "**Consumer Care, Unit Sale Price, Country of Origin & Readability Rules:**\n\n"
                "- **Consumer Care (`Rule 6(2)`):** Must print a contact name/office, address, phone/toll-free number, and email *(if available)* for consumer complaints.\n"
                "- **Unit Sale Price (`Rule 6(11)`):** Price per g/kg/ml/l/unit (for example, `₹0.20 per g` on a `₹50 / 250 g` snack pack), helping buyers compare sizes. Exact `1 kg` / `1 L` / `1 unit` or combo packs are exempt.\n"
                "- **Country of Origin (`Rule 6(1)(aa)`):** Mandatory for **imported** packages; the separate e-commerce COO filter (`Rule 6(10A)`) is deferred until `2027-07-01` (`G.S.R. 312(E)`).\n"
                "- **Small Pack Exemption (`Rule 26(a)`):** Packs `<= 10 g / 10 ml` are exempt from most general declarations (except **Pan Masala**, effective `2026-02-01`), whereas `10–20 g/ml` still require MRP & Net Quantity.\n"
                "- **Font Size & Contrast (`Rules 7 & 9`):** Numeral height scales with the Principal Display Panel (PDP) area; NYAYA VISION requires physical calibration before claiming exact millimeter non-compliance."
            ),
            "te": (
                "**Consumer Care, Unit Sale Price, Country of Origin & స్పష్టత నిబంధనలు:**\n\n"
                "- **Consumer Care (`Rule 6(2)`):** ఫిర్యాదుల కోసం పేరు/కార్యాలయం, చిరునామా, ఫోన్ నంబర్ మరియు అందుబాటులో ఉంటే ఇమెయిల్ ఉండాలి.\n"
                "- **Unit Sale Price (`Rule 6(11)`):** ప్రతి g/kg/ml/l కు ధర (ఉదా: 250 g ₹50 ప్యాకెట్ పై `₹0.20/g`); అయితే 1 kg / 1 L ప్యాకెట్లకు మినహాయింపు ఉంది.\n"
                "- **Country of Origin (`Rule 6(1)(aa)`):** దిగుమతి చేసుకున్న వస్తువులకు తప్పనిసరి.\n"
                "- **చిన్న ప్యాకెట్ మినహాయింపు (`Rule 26(a)`):** 10 g / 10 ml లోపు ప్యాకెట్లు (పాన్ మసాలా తప్ప) చాలా వివరాల నుండి మినహాయింపు పొందుతాయి.\n"
                "- **ఫాంట్ & స్పష్టత (`Rules 7 & 9`):** అక్షరాలు మరియు అంకెలు కనీస పరిమాణంలో, స్పష్టమైన కాంట్రాస్ట్‌లో ఉండాలి."
            ),
            "hi": (
                "**Consumer Care, Unit Sale Price, Country of Origin और पठनीयता नियम:**\n\n"
                "- **Consumer Care (`Rule 6(2)`):** शिकायत के लिए संपर्क व्यक्ति/कार्यालय का नाम, पता, फोन/टोल-फ्री नंबर और ईमेल (यदि उपलब्ध हो) होना चाहिए।\n"
                "- **Unit Sale Price (`Rule 6(11)`):** प्रति g/kg/ml/l कीमत (जैसे 250 g ₹50 पैक पर `₹0.20/g`); 1 kg / 1 L व मल्टी-पीस पैक को छूट है।\n"
                "- **Country of Origin (`Rule 6(1)(aa)`):** आयातित उत्पादों पर देश का नाम लिखना अनिवार्य है।\n"
                "- **छोटे पैक की छूट (`Rule 26(a)`):** 10 g / 10 ml तक के पैक (पान मसाला को छोड़कर) सामान्य घोषणाओं से मुक्त हैं।\n"
                "- **फ़ॉन्ट और स्पष्टता (`Rules 7 & 9`):** पैनल क्षेत्रफल के अनुसार न्यूनतम फ़ॉन्ट ऊँचाई और साफ कंट्रास्ट जरूरी है।"
            ),
            "roman_te": (
                "**Mukhya declarations mariyu rules:**\n"
                "- **Consumer Care (`Rule 6(2)`):** Complaints kosam phone/toll-free, email, mariyu address undali.\n"
                "- **Unit Sale Price (`Rule 6(11)`):** Per gram/kg/litre price (1 kg / 1 L packs ki exemption undi).\n"
                "- **Country of Origin (`Rule 6(1)(aa)`):** Imported goods ki mandatory.\n"
                "- **Small Pack (`Rule 26(a)`):** <= 10 g / 10 ml packs ki exemptions untayi (Pan Masala tappa)."
            ),
            "roman_hi": (
                "**Zaroori declarations aur rules:**\n"
                "- **Consumer Care (`Rule 6(2)`):** Complaint ke liye phone/toll-free, email aur office address hona chahiye.\n"
                "- **Unit Sale Price (`Rule 6(11)`):** Per gram/kg/litre keemat (1 kg / 1 L pack ko chhoot hai).\n"
                "- **Country of Origin (`Rule 6(1)(aa)`):** Imported products par likhna zaroori hai.\n"
                "- **Small Pack (`Rule 26(a)`):** <= 10 g / 10 ml packs ko aam chhoot milti hai (Pan Masala ko chhodkar)."
            ),
        },
        simple_responses={
            "en": "Retail packages also cover **Consumer Care** contact details, **Unit Sale Price** (except 1kg/1L), **Country of Origin** on imports, **Rule 7/9** legibility, and `<=10g/10ml` small-pack exemptions.",
            "te": "ప్యాకెట్లపై **Consumer Care**, **Unit Sale Price** (1kg/1L తప్ప), దిగుమతులకు **Country of Origin**, ఫాంట్ స్పష్టత, మరియు `<=10g/10ml` మినహాయింపు నియమాలు కూడా ఉంటాయి.",
            "hi": "पैकेट पर **Consumer Care**, **Unit Sale Price** (1kg/1L छोड़कर), आयात पर **Country of Origin**, फ़ॉन्ट स्पष्टता और `<=10g/10ml` छोटे पैक छूट भी लागू होते हैं।",
            "roman_te": "Packets paina Consumer Care, Unit Sale Price, imported goods ki Country of Origin, mariyu <=10g/10ml exemptions kuda varthistayi.",
            "roman_hi": "Packets par Consumer Care, Unit Sale Price, imported goods par Country of Origin aur <=10g/10ml exemptions bhi lagu hoti hain.",
        },
    ),
    KnowledgeTopic(
        topic_id="packaged_label_checklist",
        keywords=(
            "what information should a packaged product label contain", "mandatory declarations",
            "what should a package contain", "label requirements", "declarations list", "must show on label",
            "ప్యాకెట్ పై ఏ వివరాలు ఉండాలి", "లేబుల్ వివరాలు", "తప్పనిసరి వివరాలు",
            "पैकेट पर क्या जानकारी होनी चाहिए", "अनिवार्य घोषणाएं", "लेबल पर क्या होना चाहिए",
        ),
        rule_ids=("LM-PCR-R6-1A", "LM-PCR-R6-1B", "LM-PCR-R6-1C", "LM-PCR-R6-1D", "LM-PCR-R6-1E", "LM-PCR-R6-2"),
        responses={
            "en": (
                "A standard retail packaged commodity label under **Rule 6** (subject to Rule 3 and Rule 26 exemptions) normally declares:\n\n"
                "1. **Product / Generic Name** (`Rule 6(1)(b)`) — e.g., *Gluco Biscuits*.\n"
                "2. **Net Quantity** (`Rule 6(1)(c)`) — e.g., `250 g` or `1 L` (never `'when packed'`).\n"
                "3. **Maximum Retail Price (MRP)** (`Rule 6(1)(e)`) — with **`inclusive of all taxes`** in `₹` / `Rs.`.\n"
                "4. **Manufacturer / Packer / Importer Name & Complete Address** including 6-digit PIN code (`Rule 6(1)(a)`; FSSAI provisions also apply to food).\n"
                "5. **Manufacture / Packing Date & Best Before / Use By** (`Rule 6(1)(d)` & `Rule 6(1)(da)`).\n"
                "6. **Consumer Care Details** (`Rule 6(2)`) — address, phone/toll-free, and email.\n"
                "7. **Conditional:** **Country of Origin** for imports (`Rule 6(1)(aa)`) and **Unit Sale Price** (`Rule 6(11)`).\n\n"
                "_Tip: You can upload Front, Back, and Side photos of any food packet right here to see which declarations OCR can detect._"
            ),
            "te": (
                "**Rule 6** ప్రకారం సాధారణంగా ప్రతి రిటైల్ ప్యాకెట్ లేబుల్ పై ఈ క్రింది వివరాలు ఉండాలి:\n\n"
                "1. **వస్తువు సాధారణ పేరు (Generic Name)** (`Rule 6(1)(b)`).\n"
                "2. **నికర పరిమాణం (Net Quantity)** (`Rule 6(1)(c)`) — `g`, `kg`, `ml`, `l` యూనిట్లలో.\n"
                "3. **MRP** (`Rule 6(1)(e)`) — `'inclusive of all taxes'` అనే వాక్యంతో ₹ ధర.\n"
                "4. **తయారీదారు / ప్యాకర్ పేరు & 6 అంకెల PIN కోడ్‌తో పూర్తి చిరునామా** (`Rule 6(1)(a)`; ఆహార వస్తువులకు FSSAI వివరాలు).\n"
                "5. **తయారీ తేదీ & Best Before / Use By** (`Rule 6(1)(d)`, `6(1)(da)`).\n"
                "6. **Consumer Care వివరాలు** (`Rule 6(2)`) — ఫోన్ నంబర్, ఇమెయిల్, చిరునామా.\n"
                "7. **అవసరమైన చోట:** దిగుమతి వస్తువులకు **Country of Origin** మరియు **Unit Sale Price**.\n\n"
                "_మీరు ఏదైనా ఆహార ప్యాకెట్ Front, Back ఫోటోలను ఇక్కడే అప్‌లోడ్ చేసి తనిఖీ చేయవచ్చు._"
            ),
            "hi": (
                "**Rule 6** के अनुसार एक मानक खुदरा पैकेट के लेबल पर आमतौर पर ये घोषणाएं होनी चाहिए:\n\n"
                "1. **उत्पाद का सामान्य नाम** (`Rule 6(1)(b)`)।\n"
                "2. **शुद्ध मात्रा (Net Quantity)** (`Rule 6(1)(c)`) — `g`, `kg`, `ml`, `l` में।\n"
                "3. **MRP** (`Rule 6(1)(e)`) — `'inclusive of all taxes'` के साथ ₹ में कीमत।\n"
                "4. **निर्माता / पैकर का नाम व 6-अंकों के PIN कोड सहित पूरा पता** (`Rule 6(1)(a)`; खाद्य वस्तुओं पर FSSAI विवरण)।\n"
                "5. **निर्माण तिथि और Best Before / Use By** (`Rule 6(1)(d)`, `6(1)(da)`)।\n"
                "6. **Consumer Care विवरण** (`Rule 6(2)`) — संपर्क फोन, ईमेल और पता।\n"
                "7. **शर्त-आधारित:** आयातित सामान पर **Country of Origin** और लागू होने पर **Unit Sale Price**।\n\n"
                "_आप किसी भी खाद्य पैकेट की Front और Back फोटो यहीं अपलोड करके जांच सकते हैं।_"
            ),
            "roman_te": (
                "Oka packaged product label paina ee mukhya declarations undali:\n"
                "1. **Product Name**, 2. **Net Quantity** (`g/kg/ml/l`), 3. **MRP (`Incl. of all taxes`)**, "
                "4. **Manufacturer Name & Address with PIN code**, 5. **Mfg Date & Best Before**, "
                "6. **Consumer Care contact**, 7. **Country of Origin** (import goods ki) & **Unit Sale Price**.\n\n"
                "Meeru ikkade packet Front & Back photos upload chesi check cheyyachu."
            ),
            "roman_hi": (
                "Ek packaged product label par yeh zaroori declarations honi chahiye:\n"
                "1. **Product Name**, 2. **Net Quantity** (`g/kg/ml/l`), 3. **MRP (`Incl. of all taxes`)**, "
                "4. **Manufacturer Name & Address with PIN code**, 5. **Mfg Date & Best Before**, "
                "6. **Consumer Care contact**, 7. **Country of Origin** (import goods par) aur **Unit Sale Price**.\n\n"
                "Aap yahin packet ki Front aur Back photo upload karke check kar sakte hain."
            ),
        },
        simple_responses={
            "en": "A typical retail packet must show Generic Name, Net Quantity, MRP (inclusive of all taxes), Manufacturer/Packer address with PIN, Manufacture Date / Best Before, Consumer Care, and Country of Origin if imported.",
            "te": "సాధారణ ప్యాకెట్ పై వస్తువు పేరు, బరువు, పన్నులతో MRP, తయారీదారు చిరునామా, తేదీలు మరియు కస్టమర్ కేర్ వివరాలు ఉండాలి.",
            "hi": "एक सामान्य पैकेट पर नाम, वजन, कर सहित MRP, निर्माता का पता, तारीखें और कस्टमर केयर नंबर होना जरूरी है।",
            "roman_te": "Packet paina Product Name, Net Quantity, MRP, Manufacturer address, Dates mariyu Consumer Care details undali.",
            "roman_hi": "Packet par Product Name, Net Quantity, MRP, Manufacturer address, Dates aur Consumer Care hona chahiye.",
        },
    ),
    KnowledgeTopic(
        topic_id="legal_metrology_act",
        keywords=(
            "legal metrology act", "act 2009", "section 18", "section 36", "statutory basis", "legal metrology",
            "లీగల్ మెట్రాలజీ చట్టం", "చట్టం 2009", "లీగల్ మెట్రాలజీ",
            "लीगल मेट्रोलॉजी अधिनियम", "कानून 2009", "लीगल मेट्रोलॉजी",
        ),
        rule_ids=("LM-PCR-R3-SCOPE", "LM-PCR-R6-1E"),
        responses={
            "en": (
                "The **Legal Metrology Act, 2009** is India's central law ensuring accurate weights, measures, and honest packaging declarations.\n\n"
                "- **Section 18 (Pre-packaged Commodities):** Prohibits making, packing, importing, or selling any packaged commodity unless it complies with standard quantities and mandatory declarations.\n"
                "- **Section 36 (Penalties):** Prescribes fines and penalties for selling non-standard or misdeclared packages or charging above MRP.\n"
                "- **Rules Framework:** Specific label details are governed by the **Legal Metrology (Packaged Commodities) Rules, 2011** under the Department of Consumer Affairs."
            ),
            "te": (
                "**Legal Metrology Act, 2009** భారతదేశంలో ఖచ్చితమైన తూనికలు, కొలతలు మరియు ప్యాకేజ్డ్ వస్తువులపై నిజాయితీ గల లేబులింగ్‌ను నిర్ధారించే కేంద్ర చట్టం.\n\n"
                "- **Section 18:** నిర్ణీత కొలతలు మరియు తప్పనిసరి ప్రకటనలు లేకుండా ప్యాకేజ్డ్ వస్తువులను అమ్మడం లేదా ప్యాక్ చేయడం నిషేధం.\n"
                "- **Section 36:** తప్పుడు వివరాలు ఉన్నా లేదా MRP కంటే ఎక్కువ ధరకు విక్రయించినా జరిమానా విధిస్తారు.\n"
                "- పూర్తి లేబుల్ నియమాలు **Legal Metrology (Packaged Commodities) Rules, 2011** లో ఉన్నాయి."
            ),
            "hi": (
                "**Legal Metrology Act, 2009** भारत में सही तौल, माप और पैकेज्ड वस्तुओं पर ईमानदार लेबलिंग सुनिश्चित करने वाला केंद्रीय कानून है।\n\n"
                "- **Section 18:** मानक मात्रा और अनिवार्य घोषणाओं के बिना कोई भी पैकेज्ड वस्तु बेचने या पैक करने पर रोक लगाता है।\n"
                "- **Section 36:** बिना सही घोषणा के सामान बेचने या MRP से ज्यादा कीमत लेने पर जुर्माने का प्रावधान करता है।\n"
                "- विस्तृत लेबल नियम **Legal Metrology (Packaged Commodities) Rules, 2011** में दिए गए हैं।"
            ),
            "roman_te": (
                "**Legal Metrology Act, 2009** bharatadesam lo correct weights & package declarations ni control chese main law.\n"
                "- **Section 18:** Mandatory declarations lekunda packaged items sell cheyyakudadu.\n"
                "- **Section 36:** Label violations leda MRP kante ekkuva charge cheste penalty padutundi."
            ),
            "roman_hi": (
                "**Legal Metrology Act, 2009** Bharat mein sahi taul, maap aur packaged label declarations ko niyantrit karne wala mukhya kanoon hai.\n"
                "- **Section 18:** Mandatory declarations ke bina packaged items bechna mana hai.\n"
                "- **Section 36:** Label violation ya MRP se zyada charge par jurmana lagta hai."
            ),
        },
        simple_responses={
            "en": "The **Legal Metrology Act, 2009** protects buyers by requiring accurate net quantities, declared prices (MRP), and truthful package labels across India.",
            "te": "**Legal Metrology Act, 2009** వినియోగదారులకు ఖచ్చితమైన బరువు, MRP మరియు నిజాయితీ గల లేబుల్స్ అందేలా చూస్తుంది.",
            "hi": "**Legal Metrology Act, 2009** ग्राहकों को सही वजन, MRP और ईमानदार पैकेट लेबल की कानूनी सुरक्षा देता है।",
            "roman_te": "**Legal Metrology Act, 2009** buyers ki correct weight, MRP mariyu genuine package labels undela chustundi.",
            "roman_hi": "**Legal Metrology Act, 2009** customers ko sahi wazan, MRP aur sachchi label jankari ki suraksha deta hai.",
        },
    ),
    KnowledgeTopic(
        topic_id="pcr_2011",
        keywords=(
            "packaged commodities rules", "pcr 2011", "rules 2011", "gazette", "amendments",
            "ప్యాకేజ్డ్ కమోడిటీస్ రూల్స్", "నియమాలు 2011",
            "पैकेज्ड कमोडिटीज रूल्स", "नियम 2011",
        ),
        rule_ids=("LM-PCR-R3-SCOPE", "LM-PCR-R6-1A", "LM-PCR-R6-1E"),
        responses={
            "en": (
                "The **Legal Metrology (Packaged Commodities) Rules, 2011** (`G.S.R. 202(E)`) define exact label declarations, exemptions, and font/readability standards for retail packages in India:\n\n"
                "- **Rule 3 (Scope):** Excludes retail packs above `25 kg / 25 L` (`50 kg` for cement/fertilizers/agri) and industrial/institutional consumers.\n"
                "- **Rule 6 (Mandatory Declarations):** Product name, Net Quantity, MRP inclusive of taxes, Manufacturer/Packer/Importer address with PIN, Manufacture Date, Best Before/Use By, Consumer Care, Unit Sale Price, and Country of Origin (imports).\n"
                "- **Rules 7 & 9:** Font height/width by Principal Display Panel (PDP) area and clear colour contrast.\n"
                "- **Amendments Tracked:** Pan Masala small-pack exclusion (`G.S.R. 881(E)`), Unit Sale Price (`G.S.R. 722(E)`), e-commerce Country of Origin deferral to `2027-07-01` (`G.S.R. 312(E)`), and optional cosmetic veg/non-veg dot (`G.S.R. 826(E)`)."
            ),
            "te": (
                "**Legal Metrology (Packaged Commodities) Rules, 2011** (`G.S.R. 202(E)`) రిటైల్ ప్యాకెట్లపై ఉండాల్సిన పూర్తి వివరాలను నిర్దేశిస్తాయి:\n\n"
                "- **Rule 3:** 25 kg / 25 L పైబడిన ప్యాకెట్లు మరియు industrial/institutional వినియోగానికి మినహాయింపులు.\n"
                "- **Rule 6:** వస్తువు పేరు, Net Quantity, పన్నులతో MRP, తయారీదారు చిరునామా, తేదీలు, Consumer Care, Unit Sale Price, దిగుమతులకు Country of Origin.\n"
                "- **Rules 7 & 9:** ప్యాకెట్ PDP విస్తీర్ణం ఆధారంగా అక్షర పరిమాణం, స్పష్టమైన కాంట్రాస్ట్ మరియు ఇంగ్లీష్ లేదా హిందీ భాష."
            ),
            "hi": (
                "**Legal Metrology (Packaged Commodities) Rules, 2011** (`G.S.R. 202(E)`) खुदरा पैकेटों के लिए अनिवार्य घोषणाएं और पठनीयता मानक तय करते हैं:\n\n"
                "- **Rule 3:** `25 kg / 25 L` से बड़े पैक और औद्योगिक/संस्थागत उपयोग के लिए छूट।\n"
                "- **Rule 6:** उत्पाद नाम, Net Quantity, कर सहित MRP, निर्माता पता, तारीखें, Consumer Care, Unit Sale Price और आयातित वस्तुओं पर Country of Origin।\n"
                "- **Rules 7 & 9:** PDP क्षेत्रफल के अनुसार फ़ॉन्ट आकार, स्पष्ट कंट्रास्ट और हिंदी (देवनागरी) या अंग्रेज़ी भाषा।"
            ),
            "roman_te": (
                "**Packaged Commodities Rules, 2011 (`G.S.R. 202(E)`)** retail packets paina Rule 6 declarations (MRP, Net Quantity, Address, Dates, Consumer Care), Rule 3 bulk limits (`>25 kg/25 L`), mariyu Rule 7/9 readability standards ni define chestayi."
            ),
            "roman_hi": (
                "**Packaged Commodities Rules, 2011 (`G.S.R. 202(E)`)** retail packets ke liye Rule 6 declarations (MRP, Net Quantity, Address, Dates, Consumer Care), Rule 3 bulk limits (`>25 kg/25 L`) aur Rule 7/9 readability tay karte hain."
            ),
        },
        simple_responses={
            "en": "The **Packaged Commodities Rules, 2011** specify what retail packets must print (name, MRP, weight, dates, address, consumer care), plus font sizes and small-pack exemptions.",
            "te": "**Packaged Commodities Rules, 2011** ప్రతి రిటైల్ ప్యాకెట్ పై ఉండాల్సిన MRP, బరువు, చిరునామా, తేదీలు మరియు ఫాంట్ నియమాలను వివరిస్తాయి.",
            "hi": "**Packaged Commodities Rules, 2011** बताते हैं कि हर खुदरा पैकेट पर MRP, वजन, पता, तारीखें और फ़ॉन्ट कैसे छपने चाहिए।",
            "roman_te": "**Packaged Commodities Rules, 2011** retail packet paina MRP, Net Quantity, address, dates mariyu font rules ni cheptayi.",
            "roman_hi": "**Packaged Commodities Rules, 2011** retail packet par MRP, wazan, pata, tarikh aur font rules batate hain.",
        },
    ),
    KnowledgeTopic(
        topic_id="ocr_pipeline",
        keywords=(
            "how does ocr work", "ocr", "opencv", "rapidocr", "preprocessing", "confidence", "blur",
            "bounding box", "font analysis", "text extraction", "scanning process", "how does scanning",
            "ఓసిఆర్ ఎలా పనిచేస్తుంది", "ఓసిఆర్", "ఫోటో నాణ్యత",
            "ओसीआर कैसे काम करता", "ओसीआर", "इमेज प्रोसेसिंग",
        ),
        rule_ids=("LM-PCR-R7-FONT", "LM-PCR-R9-LEGIBILITY"),
        responses={
            "en": (
                "**How Product Scanning & OCR Work in NYAYA VISION:**\n\n"
                "1. **Quality Assessment (OpenCV):** Checks blur score, brightness, contrast, glare, and skew angle while keeping the original photograph untouched.\n"
                "2. **Local OCR (RapidOCR):** Detects text lines locally across Front, Back, and Side photographs and records real coordinates and OCR confidence scores.\n"
                "3. **Declaration Mapping:** Extracts Product Name, MRP, Net Quantity, Dates, Manufacturer Address, and Consumer Care, flagging cross-side conflicts automatically.\n"
                "4. **Honest Statuses:** Blurry or missing areas are never guessed—they are marked **`Unreadable`** or **`Evidence Insufficient`** so you can upload a clearer view."
            ),
            "te": (
                "**NYAYA VISION లో స్కానింగ్ మరియు OCR పనిచేసే విధానం:**\n\n"
                "1. **ఫోటో నాణ్యత (OpenCV):** అసలు ఫోటోను మార్చకుండానే బ్లర్, బ్రైట్‌నెస్, కాంట్రాస్ట్ తనిఖీ చేసి స్పష్టతను పెంచుతుంది.\n"
                "2. **స్థానిక OCR (RapidOCR):** Front, Back, Side ఫోటోలలోని వచనాన్ని బాక్స్‌లు మరియు ఖచ్చితమైన నమ్మక స్కోరుతో చదువుతుంది.\n"
                "3. **డిక్లరేషన్ విభజన:** పేరు, MRP, Net Quantity, తేదీలు, తయారీదారు చిరునామాను వేరు చేస్తుంది.\n"
                "4. **నిజాయితీ నివేదిక:** ఫోటో మసకగా ఉంటే ఊహించకుండా `Unreadable` లేదా `Evidence Insufficient` అని స్పష్టంగా చెబుతుంది."
            ),
            "hi": (
                "**NYAYA VISION में स्कैनिंग और OCR कैसे काम करता है:**\n\n"
                "1. **फोटो गुणवत्ता (OpenCV):** मूल तस्वीर को बदले बिना धुंधलापन, रोशनी और कंट्रास्ट की जांच होती है।\n"
                "2. **स्थानीय OCR (RapidOCR):** Front, Back और Side फोटो से बाउंडिंग बॉक्स और वास्तविक कॉन्फिडेंस के साथ टेक्स्ट पढ़ा जाता है।\n"
                "3. **घोषणा पहचान:** उत्पाद नाम, MRP, Net Quantity, तारीखें और निर्माता पता अलग-अलग निकाला जाता है।\n"
                "4. **स्पष्ट पारदर्शिता:** धुंधले टेक्स्ट का सिस्टम अनुमान नहीं लगाता, बल्कि `Unreadable` या `Evidence Insufficient` दिखाता है।"
            ),
            "roman_te": (
                "**NYAYA VISION lo scanning & OCR ela pani chestayi:**\n"
                "1. **OpenCV:** Original photo marchakunda blur, light, contrast check chestundi.\n"
                "2. **RapidOCR:** Front, Back, Side photos nundi text lines & confidence scores extract chestundi.\n"
                "3. **Honest Status:** Blur ayithe guess cheyyakunda `Unreadable` leda `Evidence Insufficient` ani chupistundi."
            ),
            "roman_hi": (
                "**NYAYA VISION mein scanning aur OCR kaise kaam karte hain:**\n"
                "1. **OpenCV:** Original photo badle bina blur, brightness aur contrast check hota hai.\n"
                "2. **RapidOCR:** Front, Back, Side photos se text lines aur confidence scores nikalta hai.\n"
                "3. **Honest Status:** Dhundhla hone par andaaza lagane ke bajay `Unreadable` ya `Evidence Insufficient` dikhata hai."
            ),
        },
        simple_responses={
            "en": "NYAYA VISION uses **OpenCV** to check photo clarity and **RapidOCR** locally to read package text across Front, Back, and Side photos without inventing blurry details.",
            "te": "NYAYA VISION **OpenCV** ద్వారా ఫోటో నాణ్యతను చూసి, **RapidOCR** ద్వారా ప్యాకెట్ వివరాలను చదువుతుంది.",
            "hi": "NYAYA VISION **OpenCV** से फोटो की स्पष्टता जांचता है और **RapidOCR** से पैकेट का टेक्स्ट पढ़ता है।",
            "roman_te": "NYAYA VISION OpenCV tho clarity check chesi, RapidOCR tho packet text chaduvutundi.",
            "roman_hi": "NYAYA VISION OpenCV se clarity check karke RapidOCR se packet text padhta hai.",
        },
    ),
    KnowledgeTopic(
        topic_id="rule_engine_and_workflow",
        keywords=(
            "legal rule engine", "rule engine", "how does the rule engine work", "pending_legal_review",
            "pending legal review", "status", "evidence", "report", "pdf", "docx",
            "రూల్ ఇంజిన్", "నియమాల ఇంజిన్", "నివేదిక",
            "रूल इंजन", "नियम इंजन", "रिपोर्ट",
        ),
        rule_ids=("LM-PCR-R3-SCOPE", "LM-PCR-R6-1E"),
        responses={
            "en": (
                "**How the Legal Rule Engine Works:**\n\n"
                "1. **Effective Dates & Exemptions First:** Checks whether a rule is active today (`Rule 6(10A)` is deferred to `2027-07-01`) and whether exemptions apply (food FSSAI proviso, wholesale `>25 kg/25 L`, `1 kg/1 L` Unit Sale Price exemption, `<=10 g/10 ml` small packs).\n"
                "2. **Five Clear Outcomes:** Classifies checks into `Passed`, `Potential Issues`, `Review Required`, `Not Detected`, or `Not Applicable` linked to image regions.\n"
                "3. **Human & Legal Transparency:** Rules awaiting formal sign-off remain tagged `PENDING_LEGAL_REVIEW`, and automated results never declare a product illegal by themselves."
            ),
            "te": (
                "**లీగల్ రూల్ ఇంజిన్ పనిచేసే విధానం:**\n\n"
                "1. **ముందుగా మినహాయింపుల పరిశీలన:** అమలు తేదీలు మరియు మినహాయింపులు (`Rule 3`, `Rule 26(a)`, ఆహార వస్తువులకు `FSSAI` నియమాలు) వర్తిస్తాయో లేదో తనిఖీ చేస్తుంది.\n"
                "2. **ఐదు స్పష్టమైన స్థితులు:** ఫలితాలను `Passed`, `Potential Issues`, `Review Required`, `Not Detected`, `Not Applicable` గా చూపుతుంది.\n"
                "3. **పారదర్శకత:** న్యాయ సమీక్ష పెండింగ్‌లో ఉన్న నియమాలను `PENDING_LEGAL_REVIEW` గా స్పష్టంగా చూపిస్తుంది."
            ),
            "hi": (
                "**लीगल रूल इंजन कैसे काम करता है:**\n\n"
                "1. **पहले छूट और प्रभावी तिथि की जांच:** यह देखता है कि नियम आज प्रभावी है या नहीं और क्या छूट (`Rule 3`, `Rule 26(a)`, खाद्य पदार्थों पर `FSSAI`) लागू होती है।\n"
                "2. **पांच स्पष्ट परिणाम:** हर जांच `Passed`, `Potential Issues`, `Review Required`, `Not Detected` या `Not Applicable` में वर्गीकृत होती है।\n"
                "3. **पारदर्शिता:** औपचारिक कानूनी सत्यापन से पहले नियम `PENDING_LEGAL_REVIEW` दिखाते हैं और सिस्टम अपने आप किसी उत्पाद को अवैध घोषित नहीं करता।"
            ),
            "roman_te": (
                "**Legal Rule Engine:** Munduga effective dates mariyu exemptions (`Rule 3`, `Rule 26(a)`, food FSSAI rules) check chesi taruvata 5 statuses (`Passed`, `Potential Issues`, `Review Required`, `Not Detected`, `Not Applicable`) chupistundi."
            ),
            "roman_hi": (
                "**Legal Rule Engine:** Pehle effective dates aur exemptions (`Rule 3`, `Rule 26(a)`, food FSSAI rules) check karke 5 statuses (`Passed`, `Potential Issues`, `Review Required`, `Not Detected`, `Not Applicable`) dikhata hai."
            ),
        },
        simple_responses={
            "en": "The Legal Rule Engine checks applicability and exemptions first, evaluates extracted OCR values against active Packaged Commodities Rules, and keeps unverified rules clearly marked.",
            "te": "లీగల్ రూల్ ఇంజిన్ ముందుగా మినహాయింపులను చూసి, OCR వివరాలను Legal Metrology నియమాలతో పోల్చి ఫలితాలను చూపిస్తుంది.",
            "hi": "लीगल रूल इंजन पहले छूट और लागू होने की जांच करता है, फिर OCR विवरण को नियमों से मिलाकर परिणाम दिखाता है।",
            "roman_te": "Rule Engine munduga exemptions check chesi OCR details ni rules tho compare chestundi.",
            "roman_hi": "Rule Engine pehle exemptions check karke OCR details ko rules se compare karta hai.",
        },
    ),
]


def get_topic_by_id(topic_id: str) -> KnowledgeTopic | None:
    for topic in TOPICS:
        if topic.topic_id == topic_id:
            return topic
    return None
