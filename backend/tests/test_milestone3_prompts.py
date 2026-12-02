"""Milestone 3 automated regression tests covering prompt registry, validation, synthesis, and fallbacks."""

import pytest
from pydantic import ValidationError

from app.prompts import get_prompt_version, list_prompt_versions
from app.prompts.v1 import V1_SYSTEM_PROMPT
from app.schemas.factcheck import FactCheckRequest, VerdictEnum, SourceItem
from app.schemas.rag import DocumentChunk, RAGContext, RetrievedPassage, GroundedAssessment
from app.services.claim_analyzer import claim_analyzer
from app.services.context_builder import context_builder
from app.services.embedding_service import EmbeddingService
from app.services.evidence_analyzer import EvidenceAnalysisSummary
from app.services.consistency_checker import ConsistencyResult
from app.schemas.factcheck import AssessmentAgreement
from app.services.rag_service import rag_service
from app.services.verdict_generator import verdict_generator
from app.services.response_validator import response_validator
from app.core.errors import FactCheckBaseException


def test_prompt_registry_contains_all_versions():
    versions = list_prompt_versions()
    assert set(versions) >= {"v1", "v2", "v3", "v4"}
    for v in ("v1", "v2", "v3", "v4"):
        p = get_prompt_version(v)
        assert p.version == v
        assert len(p.prompt_hash) == 16
        assert "{claim}" in p.user_prompt_template
        assert "{formatted_context}" in p.user_prompt_template


def test_v1_baseline_preserved_verbatim():
    p1 = get_prompt_version("v1")
    assert p1.system_prompt == V1_SYSTEM_PROMPT
    assert "EXCLUSIVELY against the provided <retrieved_evidence> passages" in p1.system_prompt


def test_invalid_prompt_version_rejected():
    with pytest.raises(ValueError):
        get_prompt_version("v99")
    with pytest.raises(ValueError):
        get_prompt_version("")


def test_meaningless_inputs_rejected_while_short_claims_accepted():
    for bad in ("asdf123", "qwertyuiop", "@@@@@@", "zxqv987lk"):
        with pytest.raises(ValidationError):
            FactCheckRequest(claim=bad)

    for good in ("Ice melts.", "The Sun is a star.", "Earth is round."):
        req = FactCheckRequest(claim=good)
        assert req.claim == good


def test_query_generation_preserves_conditions():
    res = claim_analyzer.analyze("Water boils at 100°C at standard atmospheric pressure.")
    joined = " ".join(res.search_queries).lower()
    assert "100" in joined
    assert "standard atmospheric pressure" in joined

    res2 = claim_analyzer.analyze("The capital of Australia is Sydney.")
    joined2 = " ".join(res2.search_queries).lower()
    assert "capital" in joined2
    assert "australia" in joined2
    assert "sydney" in joined2


def test_lightweight_embedding_mode_skips_transformer(monkeypatch):
    monkeypatch.setenv("USE_LIGHTWEIGHT_EMBEDDINGS", "true")
    from app.core import config
    monkeypatch.setattr(config.settings, "USE_LIGHTWEIGHT_EMBEDDINGS", True)
    svc = EmbeddingService()
    vec = svc.embed_query("Testing lightweight deterministic mode.")
    assert svc.model is None
    assert vec.shape == (1, 384)


def test_verdict_synthesis_preserves_justified_unverified():
    evidence_summary = EvidenceAnalysisSummary(
        analyzed_items=[],
        supporting_weight=0.0,
        contradicting_weight=0.5,
        neutral_weight=0.2,
        evidence_agreement_score=100.0,
        detected_relationships={"supports": 0, "contradicts": 1, "contextual": 0, "neutral": 0, "insufficient": 0},
    )
    consistency = ConsistencyResult(
        assessments=[],
        majority_verdict=VerdictEnum.FALSE,
        agreement=AssessmentAgreement(agreeing=2, total=3, percentage=66.7),
        has_disagreement=True,
        synthesis_notes=[],
    )
    rag_assessment = GroundedAssessment(
        claim="AI will replace all jobs within the next five years.",
        preliminary_verdict="Unverified",
        reasoning="Future prediction cannot currently be empirically verified.",
        supporting_citations=[],
        contradictory_citations=[],
        is_insufficient_evidence=True,
        evidence_coverage_score=15.0,
    )
    generated = verdict_generator.generate(
        claim=rag_assessment.claim,
        evidence_summary=evidence_summary,
        consistency_result=consistency,
        sources=[SourceItem(name="Test", domain="example.com", url="https://example.com", quality_score=70.0)],
        rag_assessment=rag_assessment,
    )
    assert generated.verdict == VerdictEnum.UNVERIFIED
    assert "Future prediction" in generated.explanation


def test_deterministic_fallback_handles_predictions_and_opinions_conservatively():
    chunk = DocumentChunk(
        chunk_id="c1",
        document_url="https://example.com/ai",
        document_title="AI Forecast",
        domain="example.com",
        text="AI may automate 30% of tasks in the next five years.",
    )
    ctx_pred = context_builder.build_context(
        "AI will replace all jobs within the next five years.",
        [RetrievedPassage(chunk=chunk, score=0.75, perspective="neutral")],
    )
    res_pred = rag_service._deterministic_grounded_assessment(ctx_pred)
    assert res_pred.preliminary_verdict == "Unverified"
    assert res_pred.is_insufficient_evidence is True

    ctx_op = context_builder.build_context(
        "This new phone is the best phone ever made.",
        [RetrievedPassage(chunk=chunk, score=0.4, perspective="neutral")],
    )
    res_op = rag_service._deterministic_grounded_assessment(ctx_op)
    assert res_op.preliminary_verdict == "Unverified"
    assert res_op.is_insufficient_evidence is True


@pytest.mark.anyio
async def test_evaluate_with_prompt_rejects_missing_key_without_silent_fallback(monkeypatch):
    monkeypatch.setattr(rag_service, "gemini_api_key", None)
    ctx = context_builder.build_context("The Sun is a star.", [])
    res = await rag_service.evaluate_with_prompt(ctx, prompt_version="v3", allow_fallback=False)
    assert res.assessment is None
    assert res.used_fallback is False
    assert res.error_message is not None
