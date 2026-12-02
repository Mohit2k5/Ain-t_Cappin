# Ain't Cappin — Prompt Iteration Log (Milestone 3)

## 1. Historical Milestone 2 Static Instruction Audit

*Note: These are historical Milestone 2 static instruction coverage scores, NOT Gemini execution scores.*

| Version | Static Instruction Coverage |
|---|---|
| V1 | 4/8 |
| V2 | 6/8 |
| V3 | 8/8 |

---

## 2. Controlled Milestone 3 Gemini Evaluation Results (Experiment E1)

- **Model:** `gemini-2.5-flash` (`temperature = 0.1`, `responseMimeType = application/json`)
- **Embedding Mode:** Sentence Transformer (`all-MiniLM-L6-v2`, 384-dim)
- **Dataset:** 10 original Milestone 2 test cases (`T01`–`T10`) with identical frozen evidence snapshots (`frozen_evidence.json`)
- **Milestone 1 Baseline Note:** Git history (`9d68b16`, Initial Commit) confirms that the earliest recoverable production prompt in the repository is identical to `V1`. No separate Milestone 1 prompt exists in repository history.

| Version | Main Change | Reason | Actual Average Score (/10) | Expected Verdict Agreement | Observed Limitations |
|---|---|---|---|---|---|
| **V1** | Original grounded assessment (`rag_service.py`) | Establish controlled baseline | **8.0 / 10** (80/100) | 6/10 | Treated 30–41% AI job displacement projections as `False` for 5-year prediction (`T07`), marked coffee-cancer risk-reduction study as `False` (`T09`), did not identify `asdf123` as gibberish (`T10`), and altered 1 URL in `T02`. |
| **V2** | Evidence specificity, claim conditions, clinical grounding, named studies | Address incomplete matching and unsupported medical efficacy claims | **8.2 / 10** (82/100) | 8/10 | Fixed `T09` (`Unverified`) and `T10` (`Unverified`), but leaked pretrained knowledge (`"Canberra"`) on `T05` despite off-topic retrieval, still marked `T07` as `False`, and altered 1 URL in `T02`. |
| **V3** | Gibberish, subjective opinion, and future prediction handling with empty-citation constraints | Address non-verifiable claims (`T07`, `T08`, `T10`) | **8.7 / 10** (87/100) | **9/10** | Best overall score; fixed `T07` (`Unverified`), `T08` (`Unverified`), `T09` (`Unverified`), and `T10` (`Unverified`). Regressed on `T05` (returned `False` in JSON while reasoning text concluded `Unverified`), kept 2 URLs on `T07`, and altered 1 URL in `T02`. |
| **V4** | Comprehensive 10-rule prompt with explicit verdict definitions and source-quality rules | Test structured multi-rule refinement | **8.4 / 10** (84/100) | 6/10 | Fixed `T05` (`Unverified` strictly grounded), but `Rule 8 (False)` overrode `Rule 2` on `T07` (`False` instead of `Unverified`) and framed `T09` risk reduction as `False` instead of `Unverified`; altered 1 URL in `T02`. |

---

## 3. Score Deltas

- **V1 → V2:** `+0.2` (8.0 → 8.2)
- **V2 → V3:** `+0.5` (8.2 → 8.7)
- **V3 → V4:** `-0.3` (8.7 → 8.4)
- **V1 (Baseline) → V3 (Selected Final):** **`+0.7`** (8.0 → 8.7)
