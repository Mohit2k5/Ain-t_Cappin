"""Prepare and freeze evidence snapshots for controlled Milestone 3 prompt evaluation."""

import argparse
import asyncio
import hashlib
import json
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


def _configure_embedding_env(embedding_mode: str) -> None:
    if embedding_mode == "sentence-transformer":
        os.environ["USE_LIGHTWEIGHT_EMBEDDINGS"] = "false"
    elif embedding_mode == "lightweight":
        os.environ["USE_LIGHTWEIGHT_EMBEDDINGS"] = "true"
    else:
        raise ValueError(f"Unsupported embedding mode: {embedding_mode}")


async def prepare_frozen_evidence(
    dataset_path: Path,
    output_path: Path,
    embedding_mode: str,
) -> Dict[str, Any]:
    _configure_embedding_env(embedding_mode)

    from app.core.config import settings
    from app.services.claim_analyzer import claim_analyzer
    from app.services.search_service import search_service
    from app.services.document_processor import document_processor
    from app.services.retriever import evidence_retriever
    from app.services.context_builder import context_builder
    from app.services.embedding_service import embedding_service

    # Trigger embedding initialization once to verify actual mode
    _ = embedding_service.embed_query("initialization check")
    actual_embedding_mode = (
        "sentence-transformer" if embedding_service.model is not None else "deterministic-lightweight"
    )
    embedding_model_name = (
        embedding_service.model_name if embedding_service.model is not None else "deterministic-ngram-hash-384"
    )

    with open(dataset_path, "r", encoding="utf-8") as f:
        test_cases: List[Dict[str, Any]] = json.load(f)

    print("=" * 60)
    print("Ain't Cappin — Frozen Evidence Preparation")
    print(f"Dataset: {dataset_path}")
    print(f"Requested embedding mode: {embedding_mode}")
    print(f"Actual embedding mode: {actual_embedding_mode}")
    print(f"Embedding model: {embedding_model_name} (dim={embedding_service.dimension})")
    print(f"Total cases: {len(test_cases)}")
    print("=" * 60)

    snapshots: List[Dict[str, Any]] = []

    for case in test_cases:
        test_id = case["id"]
        claim = case["claim"]
        category = case.get("category", "normal")
        print(f"\n[{test_id}] Retrieving evidence for: {claim}")

        if category == "invalid":
            rag_context = context_builder.build_context(claim, [])
            context_hash = hashlib.sha256(rag_context.formatted_context.encode("utf-8")).hexdigest()[:16]
            snapshot = {
                "test_id": test_id,
                "claim": claim,
                "category": category,
                "expected_verdict": case.get("expected_verdict"),
                "generated_search_queries": [],
                "search_provider": "bypassed_invalid_input",
                "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                "requested_embedding_mode": embedding_mode,
                "actual_embedding_mode": actual_embedding_mode,
                "embedding_model": embedding_model_name,
                "embedding_dimension": embedding_service.dimension,
                "retrieved_passage_count": 0,
                "unique_sources": [],
                "passages": [],
                "formatted_context": rag_context.formatted_context,
                "context_hash": context_hash,
            }
            snapshots.append(snapshot)
            print(f"[{test_id}] Bypassed web search for invalid input (empty evidence)")
            print(f"[{test_id}] Context hash: {context_hash}")
            continue

        analysis = claim_analyzer.analyze(claim)
        search_candidates = await search_service.execute_searches(analysis.search_queries[:3])
        processed_documents = await document_processor.process_candidates(search_candidates[:4])
        retrieved_passages = evidence_retriever.retrieve_evidence(
            claim=claim,
            documents=processed_documents,
            search_queries=analysis.search_queries,
        )
        rag_context = context_builder.build_context(claim, retrieved_passages)
        context_hash = hashlib.sha256(rag_context.formatted_context.encode("utf-8")).hexdigest()[:16]

        provider_name = (
            "tavily" if settings.TAVILY_API_KEY else ("serpapi" if settings.SERPAPI_API_KEY else "duckduckgo/mock")
        )

        serialized_passages = []
        for idx, p in enumerate(retrieved_passages, start=1):
            serialized_passages.append(
                {
                    "rank": idx,
                    "chunk_id": p.chunk.chunk_id,
                    "text": p.chunk.text,
                    "source_title": p.chunk.document_title,
                    "domain": p.chunk.domain,
                    "url": p.chunk.document_url,
                    "relevance_score": p.score,
                    "perspective": p.perspective,
                }
            )

        snapshot = {
            "test_id": test_id,
            "claim": claim,
            "category": category,
            "expected_verdict": case.get("expected_verdict"),
            "generated_search_queries": analysis.search_queries,
            "search_provider": provider_name,
            "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
            "requested_embedding_mode": embedding_mode,
            "actual_embedding_mode": actual_embedding_mode,
            "embedding_model": embedding_model_name,
            "embedding_dimension": embedding_service.dimension,
            "retrieved_passage_count": len(serialized_passages),
            "unique_sources": rag_context.unique_sources,
            "passages": serialized_passages,
            "formatted_context": rag_context.formatted_context,
            "context_hash": context_hash,
        }
        snapshots.append(snapshot)
        print(f"[{test_id}] Evidence snapshot saved ({len(serialized_passages)} passages, {len(rag_context.unique_sources)} sources)")
        print(f"[{test_id}] Context hash: {context_hash}")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "created_at_utc": datetime.now(timezone.utc).isoformat(),
        "dataset": str(dataset_path.relative_to(BACKEND_ROOT)),
        "requested_embedding_mode": embedding_mode,
        "actual_embedding_mode": actual_embedding_mode,
        "embedding_model": embedding_model_name,
        "embedding_dimension": embedding_service.dimension,
        "snapshots": snapshots,
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)

    print(f"\nSaved frozen evidence to: {output_path}")
    return payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Prepare frozen evidence snapshots for Milestone 3 evaluation.")
    parser.add_argument(
        "--embedding",
        choices=["sentence-transformer", "lightweight"],
        default="sentence-transformer",
        help="Embedding mode to use during retrieval.",
    )
    parser.add_argument(
        "--dataset",
        default="evaluation/milestone3/test_cases.json",
        help="Path to test cases JSON relative to backend root.",
    )
    parser.add_argument(
        "--output",
        default=None,
        help="Output frozen evidence JSON path relative to backend root.",
    )
    args = parser.parse_args()

    dataset_path = BACKEND_ROOT / args.dataset
    if args.output:
        output_path = BACKEND_ROOT / args.output
    else:
        subdir = "transformer" if args.embedding == "sentence-transformer" else "lightweight"
        output_path = BACKEND_ROOT / "evaluation" / "milestone3" / subdir / "frozen_evidence.json"

    asyncio.run(prepare_frozen_evidence(dataset_path, output_path, args.embedding))


if __name__ == "__main__":
    main()
