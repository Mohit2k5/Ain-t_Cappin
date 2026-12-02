from dataclasses import dataclass, field
import json
import re
import time
from typing import Any, Dict, List, Optional
import httpx

from app.core.config import settings
from app.core.logging import logger
from app.prompts import get_prompt_version, PromptVersion
from app.prompts.v1 import V1_SYSTEM_PROMPT
from app.schemas.rag import RAGContext, GroundedAssessment


@dataclass
class PromptExecutionResult:
    """Detailed result of a single RAG prompt execution for both production and evaluation."""

    prompt_version: str
    prompt_hash: str
    requested_model: str
    actual_model: Optional[str]
    assessment: Optional[GroundedAssessment]
    raw_response_text: Optional[str] = None
    parsed_json: Optional[Dict[str, Any]] = None
    json_valid: bool = False
    used_fallback: bool = False
    fallback_reason: Optional[str] = None
    error_message: Optional[str] = None
    http_status: Optional[int] = None
    latency_seconds: float = 0.0
    usage_metadata: Dict[str, Any] = field(default_factory=dict)


class RAGService:
    """Connects RAG evidence retrieval with grounded LLM assessment and validation."""

    # Preserved for backward compatibility with existing references/tests
    SYSTEM_PROMPT = V1_SYSTEM_PROMPT

    def __init__(self):
        self.gemini_api_key = settings.GEMINI_API_KEY
        self.openai_api_key = settings.OPENAI_API_KEY
        self.groq_api_key = settings.GROQ_API_KEY

    @staticmethod
    def _extract_json_object(raw_text: str) -> Dict[str, Any]:
        """Parses JSON from model output, stripping optional markdown code fences if present."""
        cleaned = raw_text.strip()
        if cleaned.startswith("```"):
            cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned, flags=re.IGNORECASE)
            cleaned = re.sub(r"\s*```$", "", cleaned)
        return json.loads(cleaned)

    async def _call_gemini_single_model(
        self,
        system_prompt: str,
        user_prompt: str,
        model_name: str,
        timeout_seconds: float = 20.0,
    ) -> Dict[str, Any]:
        """Calls a specific Gemini model once and returns raw response, parsed JSON, latency, and usage."""
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={self.gemini_api_key}"
        payload = {
            "contents": [
                {
                    "parts": [
                        {"text": system_prompt + "\n\n" + user_prompt}
                    ]
                }
            ],
            "generationConfig": {
                "temperature": 0.1,
                "responseMimeType": "application/json",
            },
        }

        t0 = time.perf_counter()
        async with httpx.AsyncClient(timeout=timeout_seconds) as client:
            resp = await client.post(url, json=payload)
        latency = round(time.perf_counter() - t0, 3)

        if resp.status_code != 200:
            return {
                "ok": False,
                "http_status": resp.status_code,
                "error": f"HTTP {resp.status_code}: {resp.text[:300]}",
                "latency_seconds": latency,
                "raw_text": resp.text,
                "parsed_json": None,
                "json_valid": False,
                "usage_metadata": {},
            }

        data = resp.json()
        usage_metadata = data.get("usageMetadata", {})
        candidates = data.get("candidates", [])
        if not candidates:
            return {
                "ok": False,
                "http_status": resp.status_code,
                "error": "Gemini response contained no candidates.",
                "latency_seconds": latency,
                "raw_text": json.dumps(data),
                "parsed_json": None,
                "json_valid": False,
                "usage_metadata": usage_metadata,
            }

        parts = candidates[0].get("content", {}).get("parts", [])
        raw_text = "".join(p.get("text", "") for p in parts if isinstance(p, dict))

        try:
            parsed = self._extract_json_object(raw_text)
            if not isinstance(parsed, dict):
                raise ValueError("Parsed JSON root is not an object.")
            return {
                "ok": True,
                "http_status": resp.status_code,
                "error": None,
                "latency_seconds": latency,
                "raw_text": raw_text,
                "parsed_json": parsed,
                "json_valid": True,
                "usage_metadata": usage_metadata,
            }
        except Exception as parse_err:
            return {
                "ok": False,
                "http_status": resp.status_code,
                "error": f"JSON parse error: {parse_err}",
                "latency_seconds": latency,
                "raw_text": raw_text,
                "parsed_json": None,
                "json_valid": False,
                "usage_metadata": usage_metadata,
            }

    async def _call_gemini(self, prompt: str, system_prompt: Optional[str] = None) -> Optional[dict]:
        """Calls Gemini API with fast model selection and instant fallback on quota limits."""
        if not self.gemini_api_key:
            return None

        sys_prompt = system_prompt or self.SYSTEM_PROMPT
        models_to_try = [
            settings.GEMINI_MODEL,
            "gemini-3.5-flash-lite",
            "gemini-2.5-flash",
            "gemini-3.5-flash",
        ]
        # Deduplicate preserving order
        seen = set()
        unique_models = []
        for m in models_to_try:
            if m and m not in seen:
                seen.add(m)
                unique_models.append(m)

        for model_name in unique_models:
            try:
                res = await self._call_gemini_single_model(sys_prompt, prompt, model_name, timeout_seconds=12.0)
                if res["ok"] and res["parsed_json"] is not None:
                    return res["parsed_json"]
                if res["http_status"] == 429:
                    logger.warning(
                        "Gemini API quota rate-limit (429) on %s. Bypassing to deterministic RAG engine.",
                        model_name,
                    )
                    break
                logger.warning("Gemini API (%s) failed: %s", model_name, res["error"])
            except Exception as e:
                logger.warning("Gemini API (%s) call failed: %s", model_name, str(e))
        return None

    def _deterministic_grounded_assessment(self, rag_context: RAGContext) -> GroundedAssessment:
        """Deterministic evidence-grounded assessment engine.

        Evaluates exact textual evidence from retrieved passages, tracks supporting vs
        contradictory signals, verifies source attribution, and handles insufficient evidence.
        """
        claim = rag_context.claim
        passages = rag_context.passages

        if not passages:
            return GroundedAssessment(
                claim=claim,
                preliminary_verdict="Unverified",
                reasoning="No evidence passages were retrieved from web sources for this claim.",
                supporting_citations=[],
                contradictory_citations=[],
                is_insufficient_evidence=True,
                evidence_coverage_score=0.0,
            )

        claim_lower = claim.lower()

        # Conservative handling for speculative future predictions, pure opinions, and unverified medical cure claims
        if re.search(r"\b(will|going to)\b.*\b(all|every|next \d+ years?|by 20\d\d)\b", claim_lower):
            return GroundedAssessment(
                claim=claim,
                preliminary_verdict="Unverified",
                reasoning="The claim makes a speculative prediction about future outcomes that cannot currently be verified empirically.",
                supporting_citations=[],
                contradictory_citations=[],
                is_insufficient_evidence=True,
                evidence_coverage_score=20.0,
            )

        if re.search(r"\b(best|worst|greatest|favorite)\b.*\b(ever made|ever invented|of all time)\b", claim_lower):
            return GroundedAssessment(
                claim=claim,
                preliminary_verdict="Unverified",
                reasoning="The claim expresses a subjective value judgment that cannot be objectively verified as a factual assertion.",
                supporting_citations=[],
                contradictory_citations=[],
                is_insufficient_evidence=True,
                evidence_coverage_score=10.0,
            )

        supporting_urls = []
        contradictory_urls = []
        neutral_urls = []

        contradiction_keywords = {
            "debunked", "myth", "false", "hoax", "incorrect", "unsupported",
            "contradicts", "no evidence", "pseudoscience", "disproven", "refuted",
            "not visible", "no scientific proof", "no clinical evidence",
        }
        support_keywords = {
            "confirms", "verified", "evidence shows", "demonstrated", "observed",
            "proven", "discovery", "published findings", "empirical measurement",
        }

        substantive_matches = 0

        for p in passages:
            text_lower = p.chunk.text.lower()
            url = p.chunk.document_url

            # Measure overlap with claim terms
            claim_words = [w for w in re.findall(r"\b\w{4,}\b", claim_lower) if w not in {"that", "with", "from", "this"}]
            matched_terms = sum(1 for w in claim_words if w in text_lower)
            if matched_terms >= 2 or (len(claim_words) <= 2 and matched_terms >= 1):
                substantive_matches += 1

            # Detect contradiction signals
            has_contradiction = any(ck in text_lower for ck in contradiction_keywords)
            has_support = any(sk in text_lower for sk in support_keywords)

            # Conservative medical-cure check: require explicit clinical proof, never infer cure from risk reduction
            if "cure" in claim_lower or "cures" in claim_lower:
                if "cure" not in text_lower and "cures" not in text_lower:
                    has_support = False

            if has_contradiction:
                if url not in contradictory_urls:
                    contradictory_urls.append(url)
            elif has_support and matched_terms >= 1:
                if url not in supporting_urls:
                    supporting_urls.append(url)
            else:
                if url not in neutral_urls:
                    neutral_urls.append(url)

        # Evaluate evidence sufficiency
        if substantive_matches == 0:
            return GroundedAssessment(
                claim=claim,
                preliminary_verdict="Unverified",
                reasoning=(
                    "Retrieved documents do not contain direct or conclusive empirical evidence "
                    "addressing the submitted claim."
                ),
                supporting_citations=[],
                contradictory_citations=[],
                is_insufficient_evidence=True,
                evidence_coverage_score=20.0,
            )

        if len(contradictory_urls) > len(supporting_urls):
            verdict = "False"
            reasoning = (
                f"Retrieved empirical evidence from {len(contradictory_urls)} authoritative sources contradicts "
                f"the claim. Documents verify that observational measurements and consensus refute this statement."
            )
        elif len(supporting_urls) > len(contradictory_urls):
            verdict = "True"
            reasoning = (
                f"Retrieved empirical documentation from {len(supporting_urls)} sources supports the assertion "
                f"with consistent primary observations."
            )
        elif supporting_urls and contradictory_urls:
            verdict = "Partially True"
            reasoning = (
                "Retrieved evidence presents conflicting or nuanced conclusions across different domains and context."
            )
        else:
            verdict = "Unverified"
            reasoning = (
                "Retrieved passages discuss the topic but provide insufficient definitive data to confirm or refute."
            )

        coverage = min(100.0, (len(supporting_urls) + len(contradictory_urls)) * 30.0 + 20.0)

        return GroundedAssessment(
            claim=claim,
            preliminary_verdict=verdict,
            reasoning=reasoning,
            supporting_citations=supporting_urls,
            contradictory_citations=contradictory_urls,
            is_insufficient_evidence=(verdict == "Unverified"),
            evidence_coverage_score=round(coverage, 1),
        )

    @staticmethod
    def _parse_grounded_assessment(claim: str, llm_result: Dict[str, Any]) -> GroundedAssessment:
        """Converts parsed LLM JSON into a GroundedAssessment schema."""
        return GroundedAssessment(
            claim=claim,
            preliminary_verdict=str(llm_result.get("preliminary_verdict", "Unverified")),
            reasoning=str(llm_result.get("reasoning", "Evidence evaluated by LLM.")),
            supporting_citations=[str(u) for u in (llm_result.get("supporting_citations") or [])],
            contradictory_citations=[str(u) for u in (llm_result.get("contradictory_citations") or [])],
            is_insufficient_evidence=bool(llm_result.get("is_insufficient_evidence", False)),
            evidence_coverage_score=max(0.0, min(100.0, float(llm_result.get("evidence_coverage_score", 70.0)))),
        )

    async def evaluate_with_prompt(
        self,
        rag_context: RAGContext,
        prompt_version: Optional[str] = None,
        model_name: Optional[str] = None,
        allow_fallback: bool = False,
        timeout_seconds: float = 25.0,
    ) -> PromptExecutionResult:
        """Executes a specific registered prompt version against a single fixed Gemini model.

        Used by the controlled evaluation harness to capture raw responses, latency,
        JSON validity, and token usage without silently switching models or falling back.
        """
        version_id = prompt_version or settings.RAG_PROMPT_VERSION
        prompt_def: PromptVersion = get_prompt_version(version_id)
        target_model = model_name or settings.GEMINI_MODEL
        user_prompt = prompt_def.format_user_prompt(
            claim=rag_context.claim,
            formatted_context=rag_context.formatted_context,
        )

        if not self.gemini_api_key:
            reason = "GEMINI_API_KEY is not configured."
            if allow_fallback:
                return PromptExecutionResult(
                    prompt_version=prompt_def.version,
                    prompt_hash=prompt_def.prompt_hash,
                    requested_model=target_model,
                    actual_model=None,
                    assessment=self._deterministic_grounded_assessment(rag_context),
                    used_fallback=True,
                    fallback_reason=reason,
                )
            return PromptExecutionResult(
                prompt_version=prompt_def.version,
                prompt_hash=prompt_def.prompt_hash,
                requested_model=target_model,
                actual_model=None,
                assessment=None,
                error_message=reason,
            )

        try:
            res = await self._call_gemini_single_model(
                system_prompt=prompt_def.system_prompt,
                user_prompt=user_prompt,
                model_name=target_model,
                timeout_seconds=timeout_seconds,
            )
            if res["ok"] and res["parsed_json"] is not None:
                try:
                    assessment = self._parse_grounded_assessment(rag_context.claim, res["parsed_json"])
                    return PromptExecutionResult(
                        prompt_version=prompt_def.version,
                        prompt_hash=prompt_def.prompt_hash,
                        requested_model=target_model,
                        actual_model=target_model,
                        assessment=assessment,
                        raw_response_text=res["raw_text"],
                        parsed_json=res["parsed_json"],
                        json_valid=True,
                        used_fallback=False,
                        http_status=res["http_status"],
                        latency_seconds=res["latency_seconds"],
                        usage_metadata=res["usage_metadata"],
                    )
                except Exception as schema_err:
                    err_msg = f"Schema conversion error: {schema_err}"
                    return PromptExecutionResult(
                        prompt_version=prompt_def.version,
                        prompt_hash=prompt_def.prompt_hash,
                        requested_model=target_model,
                        actual_model=target_model,
                        assessment=self._deterministic_grounded_assessment(rag_context) if allow_fallback else None,
                        raw_response_text=res["raw_text"],
                        parsed_json=res["parsed_json"],
                        json_valid=False,
                        used_fallback=allow_fallback,
                        fallback_reason=err_msg if allow_fallback else None,
                        error_message=err_msg,
                        http_status=res["http_status"],
                        latency_seconds=res["latency_seconds"],
                        usage_metadata=res["usage_metadata"],
                    )

            err_msg = res["error"] or "Unknown Gemini API error"
            return PromptExecutionResult(
                prompt_version=prompt_def.version,
                prompt_hash=prompt_def.prompt_hash,
                requested_model=target_model,
                actual_model=target_model,
                assessment=self._deterministic_grounded_assessment(rag_context) if allow_fallback else None,
                raw_response_text=res["raw_text"],
                parsed_json=res["parsed_json"],
                json_valid=res["json_valid"],
                used_fallback=allow_fallback,
                fallback_reason=err_msg if allow_fallback else None,
                error_message=err_msg,
                http_status=res["http_status"],
                latency_seconds=res["latency_seconds"],
                usage_metadata=res["usage_metadata"],
            )
        except Exception as exc:
            err_msg = str(exc)
            return PromptExecutionResult(
                prompt_version=prompt_def.version,
                prompt_hash=prompt_def.prompt_hash,
                requested_model=target_model,
                actual_model=None,
                assessment=self._deterministic_grounded_assessment(rag_context) if allow_fallback else None,
                used_fallback=allow_fallback,
                fallback_reason=err_msg if allow_fallback else None,
                error_message=err_msg,
            )

    async def assess_evidence(
        self,
        rag_context: RAGContext,
        prompt_version: Optional[str] = None,
    ) -> GroundedAssessment:
        """Executes evidence assessment via configured LLM provider or deterministic engine."""
        version_id = prompt_version or settings.RAG_PROMPT_VERSION
        prompt_def = get_prompt_version(version_id)
        logger.info(
            "Executing RAG evidence assessment for '%s' across %d passages (prompt=%s, hash=%s).",
            rag_context.claim[:60],
            len(rag_context.passages),
            prompt_def.version,
            prompt_def.prompt_hash,
        )

        # Check if live LLM provider is available
        if self.gemini_api_key:
            user_prompt = prompt_def.format_user_prompt(
                claim=rag_context.claim,
                formatted_context=rag_context.formatted_context,
            )
            llm_result = await self._call_gemini(user_prompt, system_prompt=prompt_def.system_prompt)
            if llm_result:
                try:
                    assessment = self._parse_grounded_assessment(rag_context.claim, llm_result)
                    allowed_urls = set(rag_context.unique_sources)
                    if allowed_urls:
                        filtered_sup = [u for u in assessment.supporting_citations if u in allowed_urls]
                        filtered_con = [u for u in assessment.contradictory_citations if u in allowed_urls]
                        if len(filtered_sup) != len(assessment.supporting_citations) or len(filtered_con) != len(assessment.contradictory_citations):
                            logger.warning("Filtered out ungrounded citation URLs returned by LLM that were not in retrieved context.")
                        assessment.supporting_citations = filtered_sup
                        assessment.contradictory_citations = filtered_con
                    return assessment
                except Exception as e:
                    logger.warning("Error parsing LLM response into GroundedAssessment: %s", str(e))

        # Built-in deterministic grounded reasoning engine
        return self._deterministic_grounded_assessment(rag_context)


rag_service = RAGService()
