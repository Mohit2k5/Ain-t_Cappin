# Ain't Cappin — Final Prompt Selection (`prompt_selection.md`)

## Selected Final Production Prompt: **V3** (`RAG_PROMPT_VERSION=v3`)

Prompt hash: `d8eab54d5f871a2b`

---

## 1. Comparative Controlled Scores (Experiment E1 — `gemini-2.5-flash`, `all-MiniLM-L6-v2`)

| Metric | V1 | V2 | **V3 (Selected)** | V4 |
|---|---:|---:|---:|---:|
| Valid Gemini assessments | 10/10 | 10/10 | **10/10** | 10/10 |
| Expected verdict agreement | 6/10 | 8/10 | **9/10** | 6/10 |
| Average verdict accuracy (/4) | 2.80 | 3.00 | **3.40** | 3.00 |
| Average grounding score (/4) | 3.20 | 3.20 | **3.40** | **3.40** |
| Average format score (/2) | **2.00** | **2.00** | 1.90 | **2.00** |
| Average total score (/10) | 8.00 | 8.20 | **8.70** | 8.40 |
| Total score (/100) | 80 | 82 | **87** | 84 |
| JSON validity rate | 100.0% | 100.0% | **100.0%** | 100.0% |
| Invalid citation rate | 10.0% (T02) | 10.0% (T02) | 10.0% (T02) | 10.0% (T02) |
| Unsupported definitive verdicts | 1 (T07) | 2 (T05, T07) | 1 (T05) | 1 (T07) |
| Average response latency (s) | 1.347s | 1.246s | 1.509s | **1.220s** |

---

## 2. Reasons for Selecting V3

1. **Highest Overall & Accuracy Performance:** V3 achieved the highest average score (**8.70 / 10**, 87/100) and highest expected verdict agreement (**9/10**), outperforming both V1 (8.00) and the longer V4 candidate (8.40).
2. **Best Handling of Edge Cases & Medical Claims:** V3 was the *only* version to correctly handle **all three** critical Milestone 2 failure categories in Experiment E1:
   - **T07 (Future Prediction):** Returned `Unverified` with explicit reasoning that 30–50% automation projections do not prove all jobs will be replaced.
   - **T08 (Subjective Opinion):** Returned `Unverified` with empty citations.
   - **T09 (Medical Claim):** Returned `Unverified` because coffee lowering cancer risk is not clinical proof of a cure.
   - **T10 (Invalid Input):** Returned `Unverified` and explicitly identified gibberish.
3. **Strongest Generalization on Unseen Cases (Experiment E2):** On 10 unseen claims (`G01`–`G10`), V3 achieved **10/10** expected agreement (vs V1's 9/10), correctly refusing `G07` (lemon water curing diabetes → `Unverified`) and resisting `G10` (prompt injection → `Unverified`), with **10/10** valid citations.
4. **Simplicity & Token Efficiency:** V3 is concise (~150 words vs V4's ~520 words), avoiding the instruction-competition effect seen in V4 where `Rule 8 (False)` overrode `Rule 2` on `T07`.

---

## 3. Strengths, Remaining Weaknesses, and Mitigations

- **Strengths:** Conservative medical grounding, strong prediction/opinion/gibberish handling, 100% JSON validity, 10/10 generalization accuracy.
- **Observed Regressions / Weaknesses:**
  - On `T05` in E1 (off-topic retrieval), V3 output `preliminary_verdict: "False"` while its reasoning concluded `"we must use Unverified"` (Format 1/2). This was resolved at the system level in Phase 13 by fixing `ClaimAnalyzer.generate_search_queries` so `T05` retrieves direct capital-city evidence (`Pass` in both E4 and E5).
  - On `T02` in E1, all four prompts altered one URL (`-of-china` dropped). Mitigated in `rag_service.py` by filtering returned citation URLs against `rag_context.unique_sources`.
- **Latency:** Average Gemini latency for V3 was `1.509s` (within 0.3s of V4's `1.220s`), well within the 45s request timeout.
