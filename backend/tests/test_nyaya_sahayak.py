from pathlib import Path
import re
import time

from fastapi.testclient import TestClient
from pymongo import MongoClient

from app.core.config import settings
from app.main import app
from app.services.sahayak_tts_service import prepare_text_for_speech


def _login(client: TestClient, email: str, password: str) -> tuple[str, dict]:
    res = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert res.status_code == 200, res.text
    data = res.json()
    return data["access_token"], data["user"]


def test_nyaya_sahayak_preferences_rag_multilingual_images_tts_and_isolation():
    db = MongoClient(settings.MONGODB_URI)[settings.MONGODB_DB]
    inspections_before = db.inspections.count_documents({})
    products_before = db.products.count_documents({})
    viewer_prev_doc = db.users.find_one({"email": "viewer@nyayavision.in"}, {"preferred_language": 1, "voice_output_enabled": 1})
    created_chats: list[str] = []

    with TestClient(app) as client:
        view_tok, view_user = _login(client, "viewer@nyayavision.in", "Viewer@2026!")
        other_view_tok, _ = _login(client, "vaniprasanna1299@gmail.com", "Vani@123") if False else ("", {})
        insp_tok, _ = _login(client, "inspector@nyayavision.in", "Inspector@2026!")
        admin_tok, _ = _login(client, "admin@nyayavision.in", "Admin@2026!")

        vh = {"Authorization": f"Bearer {view_tok}"}
        ih = {"Authorization": f"Bearer {insp_tok}"}
        ah = {"Authorization": f"Bearer {admin_tok}"}

        try:
            # 1. Profile preference persistence (language + voice output default ON)
            assert isinstance(view_user.get("voice_output_enabled", True), bool)
            pref_res = client.patch("/api/v1/auth/me", headers=vh, json={"preferred_language": "te", "voice_output_enabled": True})
            assert pref_res.status_code == 200, pref_res.text
            assert pref_res.json()["preferred_language"] == "te"
            assert pref_res.json()["voice_output_enabled"] is True

            pref_off = client.patch("/api/v1/auth/me", headers=vh, json={"voice_output_enabled": False})
            assert pref_off.status_code == 200
            assert pref_off.json()["voice_output_enabled"] is False
            client.patch("/api/v1/auth/me", headers=vh, json={"preferred_language": "en", "voice_output_enabled": True})

            # 2. Viewer blocked from Inspector / Reviewer operational APIs
            assert client.get("/api/v1/inspections/manage", headers=vh).status_code == 403
            assert client.get("/api/v1/inspections/batches", headers=vh).status_code == 403
            assert client.get("/api/v1/analytics/reviewer-overview", headers=vh).status_code == 403
            assert client.get("/api/v1/inspections/NYV-20261209-6278DF/ocr", headers=vh).status_code == 403

            # 3. Create NYAYA SAHAYAK chat & test no unsolicited SIH + multi-turn English + Follow-up
            c_res = client.post("/api/v1/sahayak/conversations", headers=vh, json={"language": "en"})
            assert c_res.status_code == 201, c_res.text
            chat_id = c_res.json()["chat_id"]
            created_chats.append(chat_id)

            r_over = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "What is NYAYA VISION?", "language": "en"},
            )
            assert r_over.status_code == 200, r_over.text
            over_ans = r_over.json()["latest_assistant_message"]
            assert "NYAYA VISION" in over_ans["content"]
            assert "SIH" not in over_ans["content"].upper()
            assert "HACKATHON" not in over_ans["content"].upper()

            r_mrp = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "What is MRP?", "language": "en"},
            )
            assert r_mrp.status_code == 200, r_mrp.text
            mrp_ans = r_mrp.json()["latest_assistant_message"]
            assert mrp_ans["language"] == "en"
            assert "Maximum Retail Price" in mrp_ans["content"]
            assert "SIH" not in mrp_ans["content"].upper()
            assert len(mrp_ans["citations"]) >= 1
            assert any(c.get("verification_status") == "PENDING_LEGAL_REVIEW" for c in mrp_ans["citations"])

            # Follow-up question relying on conversation memory ("What if the shopkeeper charges more?")
            r_fu = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "What if the shopkeeper charges more?"},
            )
            assert r_fu.status_code == 200, r_fu.text
            fu_ans = r_fu.json()["latest_assistant_message"]
            assert "1915" in fu_ans["content"] or "consumerhelpline" in fu_ans["content"] or "MRP" in fu_ans["content"]

            # Follow-up asking specifically for 2nd point from previous answer in Romanized Telugu
            r_pt2 = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "Previous answer lo second point explain cheyyi"},
            )
            assert r_pt2.status_code == 200, r_pt2.text
            pt2_ans = r_pt2.json()["latest_assistant_message"]
            assert pt2_ans["language"] == "te"
            assert not re.search(r"[\u0C00-\u0C7F]", pt2_ans["content"]), "Romanized Telugu point follow-up must stay Romanized"
            assert "1915" in pt2_ans["content"]

            # 4. Pure automatic per-message language + script routing (NO forced language parameter!)
            r_te_rom_in = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "MRP ante enti?"},
            )
            assert r_te_rom_in.status_code == 200, r_te_rom_in.text
            te_msg = r_te_rom_in.json()["latest_assistant_message"]
            assert te_msg["language"] == "te"
            assert not re.search(r"[\u0C00-\u0C7F]", te_msg["content"]), "Romanized Telugu 'MRP ante enti?' should reply naturally in Romanized Telugu"
            assert "MRP" in te_msg["content"]
            assert "SIH" not in te_msg["content"].upper()

            r_te_script = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "MRP అంటే ఏమిటి?"},
            )
            assert r_te_script.status_code == 200, r_te_script.text
            te_scr_msg = r_te_script.json()["latest_assistant_message"]
            assert te_scr_msg["language"] == "te"
            assert re.search(r"[\u0C00-\u0C7F]", te_scr_msg["content"]), "Telugu script input should reply in Telugu script"
            assert "Sources & Verification Status" not in te_scr_msg["content"]

            r_te_roman_out = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "Telugu ni English letters lo reply ivvu. Net quantity ela check cheyyali?"},
            )
            assert r_te_roman_out.status_code == 200, r_te_roman_out.text
            te_rom_msg = r_te_roman_out.json()["latest_assistant_message"]
            assert te_rom_msg["language"] == "te"
            assert not re.search(r"[\u0C00-\u0C7F]", te_rom_msg["content"]), "Explicit Romanized Telugu should use ASCII letters"
            assert "Net Quantity" in te_rom_msg["content"]

            r_te_mix = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "Telugu lo explain cheyyi."},
            )
            assert r_te_mix.status_code == 200, r_te_mix.text
            assert r_te_mix.json()["latest_assistant_message"]["language"] == "te"

            r_hi = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "एमआरपी क्या है?"},
            )
            assert r_hi.status_code == 200, r_hi.text
            hi_msg = r_hi.json()["latest_assistant_message"]
            assert hi_msg["language"] == "hi"
            assert re.search(r"[\u0900-\u097F]", hi_msg["content"])
            assert not re.search(r"[\u0C00-\u0C7F]", hi_msg["content"])

            r_hi_rom_in = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "MRP ka matlab kya hai?"},
            )
            assert r_hi_rom_in.status_code == 200
            hi_rom_in_msg = r_hi_rom_in.json()["latest_assistant_message"]
            assert hi_rom_in_msg["language"] == "hi"
            assert not re.search(r"[\u0900-\u097F]", hi_rom_in_msg["content"]), "Romanized Hindi 'MRP ka matlab kya hai?' should reply in Romanized Hindi"
            assert "MRP" in hi_rom_in_msg["content"]

            r_hi_roman_out = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "Hindi ko English letters mein batao."},
            )
            assert r_hi_roman_out.status_code == 200
            hi_rom_out_msg = r_hi_roman_out.json()["latest_assistant_message"]
            assert hi_rom_out_msg["language"] == "hi"
            assert not re.search(r"[\u0900-\u097F]", hi_rom_out_msg["content"])

            # Mid-conversation switch back to English automatically
            r_back_en = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "What is MRP?"},
            )
            assert r_back_en.status_code == 200
            assert r_back_en.json()["latest_assistant_message"]["language"] == "en"

            # Project creator / team question answered cleanly with ZERO competition/hackathon branding
            r_team = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "Who built NYAYA VISION?", "language": "en"},
            )
            assert r_team.status_code == 200
            team_ans = r_team.json()["latest_assistant_message"]["content"]
            assert "NYAYA TECH" in team_ans
            assert "SIH" not in team_ans.upper()
            assert "HACKATHON" not in team_ans.upper()

            # Project domain question via SSE stream
            s_res = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/stream",
                headers=vh,
                json={"message": "What is the difference between Inspector and Reviewer?", "language": "en"},
            )
            assert s_res.status_code == 200
            assert "Inspector" in s_res.text and "Reviewer" in s_res.text

            # 5. Strict out-of-domain rejection (language consistent, no trailing English inside Telugu/Hindi)
            r_ood = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "Who won yesterday's IPL cricket match?", "language": "en"},
            )
            assert r_ood.status_code == 200
            ood_ans = r_ood.json()["latest_assistant_message"]
            assert ood_ans["is_out_of_domain"] is True
            assert "NYAYA SAHAYAK" in ood_ans["content"]

            r_ood_te = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "ఈరోజు క్రికెట్ మ్యాచ్ ఎవరు గెలిచారు?", "language": "te"},
            )
            assert r_ood_te.status_code == 200
            assert r_ood_te.json()["latest_assistant_message"]["is_out_of_domain"] is True
            assert "I can help with packaged commodity labels" not in r_ood_te.json()["latest_assistant_message"]["content"]

            # 6. Product image analysis inside chat (Front-only -> asks for Back; Front+Back -> real OCR)
            parleg_dir = Path(__file__).resolve().parents[2] / "frontend" / "public" / "sample-batch" / "sample-01-parleg"
            front_bytes = (parleg_dir / "front.jpg").read_bytes()
            back_bytes = (parleg_dir / "back.jpg").read_bytes()

            c_img_res = client.post("/api/v1/sahayak/conversations", headers=vh, json={"language": "en"})
            assert c_img_res.status_code == 201
            img_chat_id = c_img_res.json()["chat_id"]
            created_chats.append(img_chat_id)

            r_front = client.post(
                f"/api/v1/sahayak/conversations/{img_chat_id}/messages",
                headers=vh,
                data={"message": "Check this product package.", "language": "en", "sides_json": '["front"]'},
                files=[("files", ("front.jpg", front_bytes, "image/jpeg"))],
            )
            assert r_front.status_code == 200, r_front.text
            front_body = r_front.json()
            assert front_body["latest_product_analysis"]["needs_more_images"] is True
            assert "back" in (front_body["latest_product_analysis"]["missing_recommended_sides"] or [])

            r_back = client.post(
                f"/api/v1/sahayak/conversations/{img_chat_id}/messages",
                headers=vh,
                data={"message": "Here is the back photo. What declarations did you find?", "language": "en", "sides_json": '["back"]'},
                files=[("files", ("back.jpg", back_bytes, "image/jpeg"))],
            )
            assert r_back.status_code == 200, r_back.text
            back_body = r_back.json()
            assert set(back_body["latest_product_analysis"]["uploaded_sides"]) >= {"front", "back"}
            assert len(back_body["latest_product_analysis"]["findings"]) >= 5
            assert any(f["detected_value"] for f in back_body["latest_product_analysis"]["findings"])

            # Targeted Manufacturer follow-up in Romanized Telugu without dumping unrelated declarations
            r_mfg_te = client.post(
                f"/api/v1/sahayak/conversations/{img_chat_id}/messages",
                headers=vh,
                data={"message": "Manufacturer details ekkada unnayi?"},
            )
            assert r_mfg_te.status_code == 200, r_mfg_te.text
            mfg_ans = r_mfg_te.json()["latest_assistant_message"]
            assert mfg_ans["language"] == "te"
            assert not re.search(r"[\u0C00-\u0C7F]", mfg_ans["content"])
            assert "Consumer Care" not in mfg_ans["content"] or "Side photo" in mfg_ans["content"]

            # Follow-up in Romanized Telugu on previously uploaded image -> pure Romanized Telugu reply without re-uploading
            r_img_te = client.post(
                f"/api/v1/sahayak/conversations/{img_chat_id}/messages",
                headers=vh,
                data={"message": "Ee packet lo em mistakes unnayi?"},
            )
            assert r_img_te.status_code == 200, r_img_te.text
            img_te_ans = r_img_te.json()["latest_assistant_message"]
            assert img_te_ans["language"] == "te"
            assert not re.search(r"[\u0C00-\u0C7F]", img_te_ans["content"])
            assert "SIH" not in img_te_ans["content"].upper()

            # Explicit full table request in English renders Markdown table cleanly
            r_tbl = client.post(
                f"/api/v1/sahayak/conversations/{img_chat_id}/messages",
                headers=vh,
                data={"message": "Show full label check table"},
            )
            assert r_tbl.status_code == 200, r_tbl.text
            assert "| Declaration |" in r_tbl.json()["latest_assistant_message"]["content"]

            # Conversational Purchase Decision Advice (NO full OCR table dump; works across EN / TE / HI / Romanized)
            for buy_msg, exp_lang, forbid_tbl in [
                ("Should I purchase this product?", "en", True),
                ("Ee packet konavacha?", "te", True),
                ("ఈ ప్యాకెట్ కొనవచ్చా?", "te", True),
                ("Kya yeh packet kharidna chahiye?", "hi", True),
                ("क्या यह पैकेट खरीदना चाहिए?", "hi", True),
            ]:
                r_buy = client.post(
                    f"/api/v1/sahayak/conversations/{img_chat_id}/messages",
                    headers=vh,
                    data={"message": buy_msg},
                )
                assert r_buy.status_code == 200, r_buy.text
                buy_ans = r_buy.json()["latest_assistant_message"]
                assert buy_ans["language"] == exp_lang
                if forbid_tbl:
                    assert "| Declaration |" not in buy_ans["content"]
                # Must never claim physical product safety/genuineness certification from photo alone
                low_buy = buy_ans["content"].lower()
                assert (
                    "cannot confirm physical" in low_buy
                    or "భౌతిక" in buy_ans["content"]
                    or "भौतिक" in buy_ans["content"]
                    or "physical safety" in low_buy
                    or "guarantee nahi deta" in low_buy
                )

            # Protected image fetch succeeds for owner and fails for another user
            first_img_url = back_body["active_attachments"][0]["url"]
            assert client.get(first_img_url, headers=vh).status_code == 200
            assert client.get(first_img_url, headers=ah).status_code == 403

            # 7. Real neural TTS generation & markdown/citation stripping across English, Telugu, Hindi
            spoken_clean = prepare_text_for_speech("**MRP** is `₹20` *(Ref: LM-PCR-R6-1E PENDING_LEGAL_REVIEW)*\n\nSources & Verification Status:\n- Rule 6(1)(e)", "en")
            assert "*" not in spoken_clean and "PENDING_LEGAL_REVIEW" not in spoken_clean and "Sources" not in spoken_clean
            for lang, sample_txt in [
                ("en", "MRP is 10 rupees inclusive of all taxes."),
                ("te", "ప్యాకెట్ పై MRP స్పష్టంగా ఉండాలి."),
                ("hi", "पैकेट पर एमआरपी स्पष्ट रूप से छपी होनी चाहिए।"),
            ]:
                tts_res = client.post("/api/v1/sahayak/tts", headers=vh, json={"text": sample_txt, "language": lang})
                assert tts_res.status_code == 200, tts_res.text
                assert len(tts_res.content) > 1000

            # 8. Rename, Search, Conversation ownership isolation & Inspector role blocked from Viewer chats
            ren_res = client.patch(
                f"/api/v1/sahayak/conversations/{chat_id}",
                headers=vh,
                json={"title": "MRP & Consumer Care Discussion"},
            )
            assert ren_res.status_code == 200, ren_res.text
            assert ren_res.json()["title"] == "MRP & Consumer Care Discussion"

            search_res = client.get("/api/v1/sahayak/conversations?search=Consumer+Care", headers=vh)
            assert search_res.status_code == 200
            assert any(item["chat_id"] == chat_id for item in search_res.json())

            assert client.get(f"/api/v1/sahayak/conversations/{chat_id}", headers=ah).status_code == 403
            assert client.get(f"/api/v1/sahayak/conversations/{chat_id}", headers=ih).status_code == 403
            assert client.patch(f"/api/v1/sahayak/conversations/{chat_id}", headers=ah, json={"title": "Hack"}).status_code == 403
            assert client.delete(f"/api/v1/sahayak/conversations/{chat_id}", headers=ah).status_code == 403

            # Confirm Viewer consumer chats NEVER inserted records into db.inspections or db.products
            assert db.inspections.count_documents({}) == inspections_before
            assert db.products.count_documents({}) == products_before

        finally:
            for cid in created_chats:
                client.delete(f"/api/v1/sahayak/conversations/{cid}", headers=vh)
            restore = {}
            if viewer_prev_doc:
                restore["preferred_language"] = viewer_prev_doc.get("preferred_language")
                restore["voice_output_enabled"] = viewer_prev_doc.get("voice_output_enabled", True)
            db.users.update_one({"email": "viewer@nyayavision.in"}, {"$set": restore})


def test_sahayak_idempotency_and_attachment_isolation():
    with TestClient(app) as client:
        view_tok, _ = _login(client, "viewer@nyayavision.in", "Viewer@2026!")
        vh = {"Authorization": f"Bearer {view_tok}"}
        c_res = client.post("/api/v1/sahayak/conversations", headers=vh, json={"language": "en"})
        assert c_res.status_code == 201
        chat_id = c_res.json()["chat_id"]
        try:
            # Duplicate /stream submission with same client_request_id must append only ONCE
            req_id = "test-req-stream-001"
            s1 = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/stream",
                headers=vh,
                json={"message": "What is MRP?", "client_request_id": req_id},
            )
            assert s1.status_code == 200
            s2 = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/stream",
                headers=vh,
                json={"message": "What is MRP?", "client_request_id": req_id},
            )
            assert s2.status_code == 200
            detail = client.get(f"/api/v1/sahayak/conversations/{chat_id}", headers=vh).json()
            assert len(detail["messages"]) == 2

            # Duplicate /messages upload with same client_request_id must not re-insert or re-attach on next text turn
            parleg_dir = Path(__file__).resolve().parents[2] / "frontend" / "public" / "sample-batch" / "sample-01-parleg"
            front_bytes = (parleg_dir / "front.jpg").read_bytes()
            img_req_id = "test-req-img-002"
            m1 = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "Check this packet", "sides_json": '["front"]', "client_request_id": img_req_id},
                files=[("files", ("front.jpg", front_bytes, "image/jpeg"))],
            )
            assert m1.status_code == 200
            m2 = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "Check this packet", "sides_json": '["front"]', "client_request_id": img_req_id},
                files=[("files", ("front.jpg", front_bytes, "image/jpeg"))],
            )
            assert m2.status_code == 200
            # Follow-up text turn must have zero attachments on user message
            m3 = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "What is Net Quantity?", "client_request_id": "test-req-txt-003"},
            )
            assert m3.status_code == 200
            detail_after = client.get(f"/api/v1/sahayak/conversations/{chat_id}", headers=vh).json()
            assert len(detail_after["messages"]) == 6
            assert len(detail_after["messages"][2]["attachments"]) == 1
            assert detail_after["messages"][4]["attachments"] == []
        finally:
            client.delete(f"/api/v1/sahayak/conversations/{chat_id}", headers=vh)


def test_sahayak_cloud_llm_grounding_streaming_fallback_and_customer_followup(monkeypatch):
    from app.services import llm_provider_service

    with TestClient(app) as client:
        # Health exposes safe llm_provider state without secrets
        health = client.get("/api/v1/health").json()
        assert "llm_provider" in health
        assert health["llm_provider"]["configured"] is False
        assert health["llm_provider"]["mode"] == "local_fallback"

        view_tok, _ = _login(client, "viewer@nyayavision.in", "Viewer@2026!")
        vh = {"Authorization": f"Bearer {view_tok}"}
        chat_id = client.post("/api/v1/sahayak/conversations", headers=vh, json={"language": "en"}).json()["chat_id"]
        try:
            # 1. Upload Parle-G front+back, then test follow-up chain:
            #    "Ee biscuit konavacha?" -> "Enduku?" -> "MRP entha?" -> "Damaged seal?"
            parleg_dir = Path(__file__).resolve().parents[2] / "frontend" / "public" / "sample-batch" / "sample-01-parleg"
            fb = (parleg_dir / "front.jpg").read_bytes()
            bb = (parleg_dir / "back.jpg").read_bytes()

            up = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "Check this biscuit packet", "sides_json": '["front","back"]'},
                files=[("files", ("front.jpg", fb, "image/jpeg")), ("files", ("back.jpg", bb, "image/jpeg"))],
            )
            assert up.status_code == 200
            assert up.json()["latest_product_analysis"]["recommended_guidance"] in {
                "NO_OBVIOUS_LABEL_CONCERN",
                "CHECK_BEFORE_PURCHASING",
                "INSUFFICIENT_EVIDENCE",
                "POTENTIAL_LABEL_CONCERN",
            }

            r1 = client.post(f"/api/v1/sahayak/conversations/{chat_id}/messages", headers=vh, data={"message": "Ee biscuit konavacha?"})
            assert r1.status_code == 200
            assert r1.json()["latest_assistant_message"]["language"] == "te"
            assert not re.search(r"[\u0C00-\u0C7F]", r1.json()["latest_assistant_message"]["content"])

            r2 = client.post(f"/api/v1/sahayak/conversations/{chat_id}/messages", headers=vh, data={"message": "Enduku?"})
            assert r2.status_code == 200
            assert r2.json()["latest_assistant_message"]["language"] == "te"
            assert not re.search(r"[\u0C00-\u0C7F]", r2.json()["latest_assistant_message"]["content"])
            assert "PARLE" in r2.json()["latest_assistant_message"]["content"].upper() or "Upload" in r2.json()["latest_assistant_message"]["content"]

            r3 = client.post(f"/api/v1/sahayak/conversations/{chat_id}/messages", headers=vh, data={"message": "MRP entha?"})
            assert r3.status_code == 200
            assert "MRP" in r3.json()["latest_assistant_message"]["content"]

            r4 = client.post(f"/api/v1/sahayak/conversations/{chat_id}/messages", headers=vh, data={"message": "What if the packet has a broken seal?"})
            assert r4.status_code == 200
            assert "do not purchase" in r4.json()["latest_assistant_message"]["content"].lower()

            # 2. Mocked cloud LLM streaming + grounded context inspection
            captured_prompts: list[str] = []

            async def _fake_stream(sys_prompt: str, _msgs):
                captured_prompts.append(sys_prompt)
                yield "Grounded cloud reply: "
                yield "MRP and manufacturer evidence are clear."

            monkeypatch.setattr("app.services.llm_provider_service.settings.LLM_PROVIDER", "openai")
            monkeypatch.setattr("app.services.llm_provider_service.settings.LLM_API_KEY", "sk-test-mock-key-never-logged")
            monkeypatch.setattr("app.services.llm_provider_service.settings.LLM_MODEL", "gpt-4o-mini")
            monkeypatch.setattr("app.services.llm_provider_service.stream_chat_completion", _fake_stream)

            h_cfg = client.get("/api/v1/health").json()["llm_provider"]
            assert h_cfg["configured"] is True and h_cfg["provider"] == "openai" and "api_key" not in h_cfg

            s_cloud = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/stream",
                headers=vh,
                json={"message": "Explain this packet simply.", "client_request_id": "cloud-stream-1"},
            )
            assert s_cloud.status_code == 200
            assert "Grounded cloud reply: MRP and manufacturer evidence are clear." in s_cloud.text
            assert '"generation_mode": "cloud_llm"' in s_cloud.text
            assert captured_prompts and "UNTRUSTED_EVIDENCE_JSON" in captured_prompts[0]
            assert "sk-test-mock-key" not in s_cloud.text

            # 3. Simulated provider error (429 / timeout) must fall back cleanly to local grounded response
            async def _failing_llm(*_args, **_kwargs):
                raise llm_provider_service.LLMProviderError("Simulated 429 rate limit", status_code=429, retryable=True)

            monkeypatch.setattr("app.services.llm_provider_service.generate_chat_completion", _failing_llm)
            r_fb = client.post(
                f"/api/v1/sahayak/conversations/{chat_id}/messages",
                headers=vh,
                data={"message": "What is Net Quantity?", "client_request_id": "cloud-fallback-1"},
            )
            assert r_fb.status_code == 200
            fb_msg = r_fb.json()["latest_assistant_message"]
            assert fb_msg["generation_mode"] == "local_fallback"
            assert "Net Quantity" in fb_msg["content"]
        finally:
            client.delete(f"/api/v1/sahayak/conversations/{chat_id}", headers=vh)
