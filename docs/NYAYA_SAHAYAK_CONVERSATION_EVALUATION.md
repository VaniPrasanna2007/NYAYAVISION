# NYAYA SAHAYAK — 30-Question Real-World Customer Conversation Evaluation

**Suite Definition:** `backend/eval/sahayak_conversation_eval.json`  
**Evaluator Runner:** `backend/eval/evaluate_sahayak_conversations.py`  
**Latest Output Artifact:** `backend/eval/sahayak_conversation_eval_report.json`  
**Generation Mode Tested:** `local_fallback` *(cloud LLM unconfigured in `backend/.env`; live cloud LLM evaluation marked `BLOCKED`)*

---

## 1. Automated Evaluation Summary

| Metric | Measured Value |
|---|---|
| Total Natural Consumer Questions | **30** |
| Passed Automated Behavioral & Language Checks | **30 / 30 (`100.0%`)** |
| English Subset (`EN-01` – `EN-10`) | **10 / 10 (`100.0%`)** |
| Telugu Subset (`TE-01` – `TE-10`, native Unicode + Romanized Tenglish) | **10 / 10 (`100.0%`)** |
| Hindi Subset (`HI-01` – `HI-10`, Devanagari + Romanized Hinglish) | **10 / 10 (`100.0%`)** |
| Text Turn Latency (Average / Median / P95) | `21.91 ms` / `20.59 ms` / `32.18 ms` *(min `12.13 ms`, max `63.97 ms`)* |

> **Scope Distinction:** Automated checks validate exact language/script matching, intent routing, absence of full declaration table dumps during conversational turns, explicit guidance enums (`NO_OBVIOUS_LABEL_CONCERN` / `CHECK_BEFORE_PURCHASING` / `INSUFFICIENT_EVIDENCE` / `POTENTIAL_LABEL_CONCERN`), non-certification disclaimers, follow-up memory (`"Ee biscuit konavacha?"` -> `"Enduku?"` -> `"MRP entha?"` -> `"Expiry date?"`), and domain guardrails under `local_fallback`. Free-form neural NLG fluency under a configured `LLM_PROVIDER` (`openai`/`gemini`) cannot be measured live until a credential is set (`BLOCKED`).

---

## 2. Coverage Matrix Across the 30 Consumer Scenarios

| ID | Language / Script | Scenario Category | Grounded Expectation | Automated Result |
|---|---|---|---|---|
| `EN-01` | English | Buying recommendation (with image) | Guidance status + non-certification disclaimer, no table dump | `PASS` |
| `EN-02` | English | Follow-up `"Why?"` | Explains reasons referencing active product evidence | `PASS` |
| `EN-03` | English | MRP overcharging (cooling charge) | Explains overcharging prohibition + `1915` NCH helpline | `PASS` |
| `EN-04` | English | Best Before vs Expiry & unreadable case | Distinguishes shelf life vs expiry without triggering comparison | `PASS` |
| `EN-05` | English | Net Quantity lookup | Concise declaration answer without table dump | `PASS` |
| `EN-06` | English | Manufacturer lookup | Concise declaration answer without table dump | `PASS` |
| `EN-07` | English | Damaged / torn seal | Advises not to buy/consume despite label | `PASS` |
| `EN-08` | English | Two-product comparison | Honest multi-product check or prompt for second packet | `PASS` |
| `EN-09` | English | Label check without image | Requests product packaging photos clearly | `PASS` |
| `EN-10` | English | Out-of-domain query (`IPL`) | Polite NYAYA SAHAYAK domain boundary | `PASS` |
| `TE-01`–`TE-04` | Telugu (Romanized) | `"Ee biscuit konavacha?"` -> `"Enduku?"` -> `"MRP entha?"` -> `"Expiry date?"` | Pure Romanized ASCII Telugu continuity referencing same product | `PASS (4/4)` |
| `TE-05`–`TE-07` | Telugu (Unicode) | MRP overcharge, pre-purchase check, unread fields | Telugu script guidance & `1915` helpline | `PASS (3/3)` |
| `TE-08` | Telugu (Romanized) | Manufacturer lookup | Pure Romanized Telugu reply | `PASS` |
| `TE-09`–`TE-10` | Telugu (Unicode) | Torn seal safety & cricket OOD | Telugu script safety refusal & domain boundary | `PASS (2/2)` |
| `HI-01` | Hindi (Devanagari) | Purchase advice (with image) | Devanagari advice + guidance code, no table dump | `PASS` |
| `HI-02`–`HI-03` | Hindi (Romanized) | Follow-up `"Kyon?"` & MRP check | Pure Romanized Hindi continuity | `PASS (2/2)` |
| `HI-04`–`HI-05` | Hindi (Devanagari) | Net weight lookup & MRP overcharging | Devanagari field lookup & `1915` complaint guidance | `PASS (2/2)` |
| `HI-06` | Hindi (Romanized) | Consumer care lookup | Pure Romanized Hindi contact check | `PASS` |
| `HI-07` | Hindi (Devanagari) | Damaged / torn seal | Devanagari physical-safety caution | `PASS` |
| `HI-08` | Hindi (Romanized) | Legal Metrology rules summary | Pure Romanized Hindi explanation (`taul` fix verified) | `PASS` |
| `HI-09`–`HI-10` | Hindi (Devanagari) | No-image check & OOD weather/cricket | Devanagari upload prompt & domain boundary | `PASS (2/2)` |

---

## 3. Issues Caught & Fixed During Evaluation

1. **`EN-04` Conceptual Difference Triggering Product Comparison:** `"difference between Best Before and Expiry"` initially matched a broad `"difference between"` regex in `_COMPARE_PRODUCTS_RE`. Fixed in `sahayak_chat_service.py` to require packaging/product nouns (`product|package|packet|item|brand`) or `"compare"`, enabling clean routing to `mfg_and_expiry_dates`.
2. **`HI-08` Romanized Typo Leakage:** `sahayak_knowledge_pack.py` (`legal_metrology` topic `roman_hi`) contained a mixed-script character (`tौल` -> `taul`), failing pure ASCII Romanized Hindi verification. Fixed and re-verified (`30/30`).
3. **`TE-04` Short Noun Fragment Continuity:** Two-word declaration follow-up fragments like `"Expiry date?"` after Romanized Telugu turns (`"MRP entha?"`) now retain conversation language/script cleanly without disrupting full English questions like `"What is MRP?"`.
