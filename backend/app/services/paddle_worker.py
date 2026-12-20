"""Isolated, persistent CPU inference process. Transport is local stdin/stdout."""
import json
import os
import sys
import time
from pathlib import Path

out = sys.stdout
sys.stdout = sys.stderr
os.environ["PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK"] = "True"
os.environ["PADDLE_PDX_CACHE_HOME"] = str(Path(__file__).resolve().parents[2]/".paddle-models")
os.environ["PADDLE_PDX_MODEL_SOURCE"] = "BOS"
import cv2
import numpy as np
from paddleocr import TextDetection, TextRecognition

names = {"en": "en_PP-OCRv5_mobile_rec", "hi": "devanagari_PP-OCRv5_mobile_rec", "te": "te_PP-OCRv3_mobile_rec"}
cv2.setNumThreads(1)
config = dict(cpu_threads=min(4, max(2, (os.cpu_count() or 2)//2)), enable_mkldnn=True, device="cpu")
detector = TextDetection(model_name="PP-OCRv5_mobile_det", **config)
readers = {}


def recognize(crops, lang):
    if lang not in readers:
        readers[lang] = TextRecognition(model_name=names[lang], **config)
    return list(readers[lang].predict(crops, batch_size=16))


def predict(path, languages):
    image = cv2.imread(path)
    t = time.perf_counter()
    boxes = list(detector.predict(image))[0]["dt_polys"]
    det = (time.perf_counter()-t)*1000
    t = time.perf_counter()
    coords, crops = [], []
    for box in boxes:
        p = np.array(box, np.float32)
        w = int(max(np.linalg.norm(p[0]-p[1]), np.linalg.norm(p[2]-p[3])))
        h = int(max(np.linalg.norm(p[0]-p[3]), np.linalg.norm(p[1]-p[2])))
        if min(w, h) < 2:
            continue
        transform = cv2.getPerspectiveTransform(p, np.float32([[0,0],[w,0],[w,h],[0,h]]))
        crop = cv2.warpPerspective(image, transform, (w,h), borderMode=cv2.BORDER_REPLICATE)
        if h > 1.6*w:
            crop = cv2.rotate(crop, cv2.ROTATE_90_COUNTERCLOCKWISE)
        crops.append(crop)
        coords.append(p.tolist())
    rows = []
    if crops:
        english = recognize(crops, "en")
        for i, r in enumerate(english):
            rows.append([coords[i], r["rec_text"], float(r["rec_score"])])
        # Try script readers only when explicitly requested or when English confidence is broadly low (non-Latin pack).
        script_start = time.perf_counter()
        uncertain = [i for i, r in enumerate(english) if r["rec_score"] < .48
                     and len(r["rec_text"]) >= 3 and not r["rec_text"].strip().isdecimal()][:12]
        broadly_non_english = len(uncertain) >= 2 and sum(1 for r in english if r["rec_score"] >= 0.72) < len(english) * 0.70
        for lang, lo, hi in [("hi",0x900,0x97f), ("te",0xc00,0xc7f)]:
            ids = list(range(len(english))) if lang in languages else (uncertain if broadly_non_english else [])
            if not ids:
                continue
            for i, r in zip(ids, recognize([crops[i] for i in ids], lang)):
                text = r["rec_text"]
                if sum(lo <= ord(c) <= hi for c in text) >= 3 and r["rec_score"] >= .70 and r["rec_score"] > rows[i][2]:
                    rows[i] = [coords[i], text, float(r["rec_score"])]
    return dict(rows=rows, script_ms=round((time.perf_counter()-script_start)*1000,1) if crops else 0, detection_ms=round(det,1), recognition_ms=round((time.perf_counter()-t)*1000,1))


if "--prepare" in sys.argv:
    for name in names.values():
        TextRecognition(model_name=name, **config)
else:
    readers["en"] = TextRecognition(model_name=names["en"], **config)
    for line in sys.stdin.buffer:
        try:
            data = predict(**json.loads(line))
        except Exception as exc:
            data = {"error": type(exc).__name__}
        print("NYV:" + json.dumps(data), file=out, flush=True)
