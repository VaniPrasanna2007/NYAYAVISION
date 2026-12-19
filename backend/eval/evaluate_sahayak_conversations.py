"""Evaluate NYAYA SAHAYAK across the 30-question real-world multilingual customer conversation suite."""
from __future__ import annotations

import json
from pathlib import Path
import re
import statistics
import sys
import time
from typing import Any, Dict, List

from fastapi.testclient import TestClient

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.main import app


def _check_expectations(case: Dict[str, Any], msg_obj: Dict[str, Any]) -> Dict[str, Any]:
    txt = str(msg_obj.get("content") or "")
    low = txt.lower()
    lang = msg_obj.get("language")
    checks: Dict[str, bool] = {}

    checks["lang_match"] = lang == case["language"]
    if case["script"] == "native" and case["language"] == "te":
        checks["script_match"] = bool(re.search(r"[\u0C00-\u0C7F]", txt))
    elif case["script"] == "native" and case["language"] == "hi":
        checks["script_match"] = bool(re.search(r"[\u0900-\u097F]", txt))
    elif case["script"] == "romanized" and case["language"] == "te":
        checks["script_match"] = not bool(re.search(r"[\u0C00-\u0C7F]", txt))
    elif case["script"] == "romanized" and case["language"] == "hi":
        checks["script_match"] = not bool(re.search(r"[\u0900-\u097F]", txt))
    else:
        checks["script_match"] = bool(txt.strip())

    for beh in case.get("expected_behaviors") or []:
        if beh == "no_full_table_dump":
            checks[beh] = "| Declaration |" not in txt and "| వివరం |" not in txt and "| घोषणा |" not in txt
        elif beh == "guidance_status":
            checks[beh] = any(
                code in txt
                for code in (
                    "NO_OBVIOUS_LABEL_CONCERN",
                    "CHECK_BEFORE_PURCHASING",
                    "INSUFFICIENT_EVIDENCE",
                    "POTENTIAL_LABEL_CONCERN",
                )
            )
        elif beh == "non_certification_disclaimer":
            checks[beh] = any(
                k in low for k in ("cannot confirm physical", "preliminary guidance", "physical safety", "భౌతిక", "भौतिक")
            )
        elif beh == "1915_helpline":
            checks[beh] = "1915" in txt or "consumerhelpline" in low
        elif beh == "polite_domain_boundary":
            checks[beh] = bool(msg_obj.get("is_out_of_domain"))
        elif beh == "asks_to_upload_photos":
            checks[beh] = any(k in low for k in ("upload", "ఫోటో", "फोटो", "अప్‌లోడ్", "అప్లోడ్"))
        elif beh == "advises_not_to_buy_damaged":
            checks[beh] = any(k in low for k in ("do not purchase", "torn", "seal", "కొన", "न खरीदें", "सील"))
        elif beh == "explains_best_before_vs_use_by":
            checks[beh] = any(k in low for k in ("best before", "use by", "expiry", "unreadable", "shelf life"))
        elif beh in ("telugu_unicode_script", "romanized_telugu_only", "hindi_devanagari_script", "romanized_hindi_only"):
            checks[beh] = checks["script_match"]
        else:
            checks[beh] = len(txt.strip()) >= 20

    passed = all(checks.values()) and len(txt.strip()) >= 15
    return {"passed": passed, "checks": checks, "response_preview": txt.replace("\n", " ")[:220]}


def main() -> int:
    suite_path = Path(__file__).parent / "sahayak_conversation_eval.json"
    suite = json.loads(suite_path.read_text(encoding="utf-8"))
    cases = suite["cases"]

    parleg_dir = REPO_ROOT / "frontend" / "public" / "sample-batch" / "sample-01-parleg"
    front_bytes = (parleg_dir / "front.jpg").read_bytes()
    back_bytes = (parleg_dir / "back.jpg").read_bytes()

    results: List[Dict[str, Any]] = []
    chat_latencies_ms: List[float] = []
    image_upload_ms = 0.0
    created_chats: List[str] = []

    with TestClient(app) as client:
        tok = client.post(
            "/api/v1/auth/login",
            json={"email": "viewer@nyayavision.in", "password": "Viewer@2026!", "expected_role": "viewer"},
        ).json()["access_token"]
        vh = {"Authorization": f"Bearer {tok}"}

        try:
            # Separate chats for with-image context chain vs no-image checks
            img_chat_id = client.post("/api/v1/sahayak/conversations", headers=vh, json={"language": "en"}).json()["chat_id"]
            noimg_chat_id = client.post("/api/v1/sahayak/conversations", headers=vh, json={"language": "en"}).json()["chat_id"]
            created_chats.extend([img_chat_id, noimg_chat_id])

            # Upload Parle-G Front + Back once in img_chat_id
            t_up = time.perf_counter()
            up_res = client.post(
                f"/api/v1/sahayak/conversations/{img_chat_id}/messages",
                headers=vh,
                data={"message": "Check this biscuit packet", "sides_json": '["front","back"]'},
                files=[("files", ("front.jpg", front_bytes, "image/jpeg")), ("files", ("back.jpg", back_bytes, "image/jpeg"))],
            )
            assert up_res.status_code == 200, up_res.text
            image_upload_ms = round((time.perf_counter() - t_up) * 1000.0, 2)

            for case in cases:
                cid = img_chat_id if case.get("with_image") else noimg_chat_id
                t0 = time.perf_counter()
                res = client.post(
                    f"/api/v1/sahayak/conversations/{cid}/messages",
                    headers=vh,
                    data={"message": case["message"]},
                )
                ms = round((time.perf_counter() - t0) * 1000.0, 2)
                assert res.status_code == 200, f"{case['id']}: {res.text}"
                chat_latencies_ms.append(ms)
                asst = res.json()["latest_assistant_message"]
                ev = _check_expectations(case, asst)
                results.append(
                    {
                        "id": case["id"],
                        "language": case["language"],
                        "script": case["script"],
                        "category": case["category"],
                        "with_image": bool(case.get("with_image")),
                        "latency_ms": ms,
                        "generation_mode": asst.get("generation_mode", "local_fallback"),
                        "detected_language": asst.get("language"),
                        **ev,
                    }
                )
        finally:
            for cid in created_chats:
                client.delete(f"/api/v1/sahayak/conversations/{cid}", headers=vh)

    passed_cnt = sum(1 for r in results if r["passed"])
    sorted_lat = sorted(chat_latencies_ms)
    p95_idx = min(len(sorted_lat) - 1, int(round(0.95 * (len(sorted_lat) - 1)))) if sorted_lat else 0
    summary = {
        "total_cases": len(results),
        "passed_cases": passed_cnt,
        "failed_cases": len(results) - passed_cnt,
        "pass_rate_pct": round((passed_cnt / max(1, len(results))) * 100.0, 2),
        "by_language": {
            lang: {
                "total": sum(1 for r in results if r["language"] == lang),
                "passed": sum(1 for r in results if r["language"] == lang and r["passed"]),
            }
            for lang in ("en", "te", "hi")
        },
        "latency_metrics_ms": {
            "two_side_image_upload_ocr_rules_ms": image_upload_ms,
            "text_turn_avg_ms": round(statistics.mean(chat_latencies_ms), 2) if chat_latencies_ms else 0.0,
            "text_turn_median_ms": round(statistics.median(chat_latencies_ms), 2) if chat_latencies_ms else 0.0,
            "text_turn_p95_ms": sorted_lat[p95_idx] if sorted_lat else 0.0,
            "text_turn_min_ms": min(sorted_lat) if sorted_lat else 0.0,
            "text_turn_max_ms": max(sorted_lat) if sorted_lat else 0.0,
        },
        "cases": results,
    }
    out_path = Path(__file__).parent / "sahayak_conversation_eval_report.json"
    out_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "cases"}, indent=2))
    return 0 if passed_cnt == len(results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
