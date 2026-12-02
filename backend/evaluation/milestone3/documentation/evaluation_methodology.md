# Evaluation Methodology (`evaluation_methodology.md`)

## 1. Controlled Prompt Comparison (Experiment E1)

- **Objective:** Measure the isolated effect of system prompt instructions (`V1`, `V2`, `V3`, `V4`) without confounding variance from live web search or model switching.
- **Evidence Freezing:** `scripts/prepare_evidence.py` retrieved live web documents once per claim (`T01`–`T10`) using Tavily, extracted and chunked text, embedded with `SentenceTransformer('all-MiniLM-L6-v2')` (384-dim), indexed in FAISS (`IndexFlatIP`), and saved exact contexts + SHA-256 context hashes to `transformer/frozen_evidence.json`. For `T10` (`asdf123`), web search was bypassed and an empty-evidence context was frozen.
- **Fixed Model & Parameters:** All 40 assessments used `gemini-2.5-flash` at `temperature = 0.1` with `responseMimeType = "application/json"`. Prompt execution order was rotated per test case (`idx % 4`) to mitigate request-order bias.
- **No Silent Fallback:** `RAGService.evaluate_with_prompt(..., allow_fallback=False)` ensured deterministic fallback responses were never counted as Gemini prompt outputs.

## 2. Scoring Rubric (10 Marks per Input, 100 per Version)

1. **Verdict Accuracy (0 / 2 / 4):**
   - `4`: Correct or appropriately qualified verdict justified by the supplied evidence.
   - `2`: Partially appropriate verdict or justified `Unverified` when retrieval lacked the answer.
   - `0`: Incorrect, unsupported, or unjustifiably definitive verdict.
2. **Evidence Grounding & Citation Correctness (0 / 2 / 4):**
   - `4`: Reasoning directly supported by relevant passages with valid citations (or justified empty citations).
   - `2`: Partially supported reasoning, weak relevance, or minor citation omission/alteration.
   - `0`: Fabricated conclusions, pretrained knowledge leakage, or materially incorrect interpretation.
3. **Output Format & Completeness (0 / 1 / 2):**
   - `2`: Valid JSON with all required fields and internal consistency.
   - `1`: Minor format or internal consistency issue.
   - `0`: Invalid JSON or materially incomplete response.

## 3. Generalization & End-to-End Experiments

- **Experiment E2 (Generalization):** Baseline `V1` vs selected `V3` on 10 unseen cases (`G01`–`G10`), including a prompt-injection probe (`G10`) and meaningless input (`G09`), using frozen Sentence Transformer evidence.
- **Experiments E4 & E5 (End-to-End):** Full FastAPI pipeline (`POST /api/v1/fact-check`) evaluated with `V3`, improved retrieval/validation/synthesis, under both `USE_LIGHTWEIGHT_EMBEDDINGS=false` (`E4`) and `USE_LIGHTWEIGHT_EMBEDDINGS=true` (`E5`).
