# Observed Limitations (`limitations.md`)

1. **LLM URL Alteration on Multi-Source Contexts (`T02` — E1, All Versions `V1`–`V4`)**
   - **Input:** `"The Great Wall of China is visible from the Moon with the naked eye."`
   - **Observed Behavior:** All four prompt versions returned `https://greatwalltravelguide.com/can-you-see-the-great-wall-from-space` instead of the exact retrieved URL `https://greatwalltravelguide.com/can-you-see-the-great-wall-of-china-from-space` (omitting `-of-china`).
   - **Mitigation:** `rag_service.py` now filters returned citation URLs against `rag_context.unique_sources` before passing citations to `EvidenceAnalyzer` and `ResponseValidator`.

2. **Retrieval Sensitivity on Relational Claims (`T04`, `T05` — E1 Frozen Snapshot)**
   - **Input:** `"Humans have only five senses."` (`T04`) and `"The capital of Australia is Sydney."` (`T05`).
   - **Observed Behavior:** The original `ClaimAnalyzer` stripped queries down to entity keywords (`"Humans"`, `"Australia"`), retrieving climate-change articles for `T04` and newspaper/hoax articles for `T05`.
   - **Resolution & Residual Risk:** Preserving full claim predicates in `ClaimAnalyzer.generate_search_queries` fixed both `T04` and `T05` in E4 and E5 (`Pass`), though live search engines can still return noisy snippets for obscure queries.

3. **Future Prediction Over-Refutation Under Strong Counter-Projections (`T07` — E4 `local-transformer`)**
   - **Input:** `"AI will replace all jobs within the next five years."`
   - **Actual Response (E4):** Final verdict `False` (confidence `75.2`), whereas expected behavior is `Unverified`.
   - **Reason:** Live search retrieved articles stating AI will displace 30–41% of jobs and create 170M new jobs, leading the model to treat projections as a refutation of `"all jobs"`. (In E5 `local-lightweight`, `V3` returned `Unverified` as expected).

4. **Prompt Internal Self-Contradiction Under Missing Evidence (`T05` — E1 `V3`)**
   - **Observed Behavior:** In E1 with off-topic evidence, `V3` set `preliminary_verdict: "False"` while its own reasoning text concluded `"Therefore, we must use Unverified."`

5. **Heuristic Confidence Score Calibration & Dataset Size**
   - The confidence formula $C = 0.35R + 0.30S + 0.20A + 0.15M$ is a deterministic heuristic, not a calibrated probability of truth. Evaluation datasets (`n=10` development, `n=10` generalization) are small due to API rate-limit constraints.
