"""Controlled Milestone 3 prompt evaluation script against frozen evidence and a fixed Gemini model."""

import argparse
import asyncio
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

REQUIRED_JSON_FIELDS = {
    "claim",
    "preliminary_verdict",
    "reasoning",
    "supporting_citations",
    "contradictory_citations",
    "is_insufficient_evidence",
    "evidence_coverage_score",
}
VALID_VERDICTS = {"True", "False", "Partially True", "Misleading", "Unverified", "Outdated"}


def _get_git_commit() -> str:
    try:
        res = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=BACKEND_ROOT.parent,
            capture_output=True,
            text=True,
            check=True,
        )
        return res.stdout.strip()
    except Exception:
        return "unknown"


def _load_existing_outputs(path: Path) -> Dict[str, Dict[str, Any]]:
    if not path.exists():
        return {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        return {item["test_id"]: item for item in data.get("results", []) if "test_id" in item}
    except Exception:
        return {}


def _save_outputs(path: Path, version: str, prompt_hash: str, model_name: str, items_by_id: Dict[str, Dict[str, Any]], ordered_ids: List[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered_results = [items_by_id[tid] for tid in ordered_ids if tid in items_by_id]
    payload = {
        "prompt_version": version,
        "prompt_hash": prompt_hash,
        "model": model_name,
        "updated_at_utc": datetime.now(timezone.utc).isoformat(),
        "results": ordered_results,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2, ensure_ascii=False)


def _validate_citation_membership(parsed_json: Optional[Dict[str, Any]], allowed_urls: List[str]) -> Dict[str, Any]:
    if not parsed_json:
        return {"valid": False, "invalid_urls": [], "reason": "No parsed JSON"}
    allowed_set = set(allowed_urls)
    sup = parsed_json.get("supporting_citations") or []
    con = parsed_json.get("contradictory_citations") or []
    invalid = [u for u in (list(sup) + list(con)) if u not in allowed_set]
    return {
        "valid": len(invalid) == 0,
        "invalid_urls": invalid,
        "supporting_count": len(sup),
        "contradictory_count": len(con),
    }


def _check_objective_schema(parsed_json: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not parsed_json or not isinstance(parsed_json, dict):
        return {"schema_ok": False, "missing_fields": sorted(REQUIRED_JSON_FIELDS), "verdict_valid": False}
    missing = sorted(REQUIRED_JSON_FIELDS - set(parsed_json.keys()))
    verdict = parsed_json.get("preliminary_verdict")
    verdict_valid = verdict in VALID_VERDICTS
    cov = parsed_json.get("evidence_coverage_score")
    cov_valid = isinstance(cov, (int, float)) and 0 <= float(cov) <= 100
    return {
        "schema_ok": len(missing) == 0 and verdict_valid and cov_valid,
        "missing_fields": missing,
        "verdict_valid": verdict_valid,
        "coverage_in_range": cov_valid,
    }


async def run_evaluation(
    versions: List[str],
    embedding_mode: str,
    evidence_path: Path,
    output_dir: Path,
    model_name: str,
    resume: bool,
    max_retries: int,
    delay_seconds: float,
) -> None:
    os.environ["USE_LIGHTWEIGHT_EMBEDDINGS"] = "false" if embedding_mode == "sentence-transformer" else "true"

    from app.prompts import get_prompt_version
    from app.schemas.rag import DocumentChunk, RAGContext, RetrievedPassage
    from app.services.rag_service import rag_service

    if not evidence_path.exists():
        raise FileNotFoundError(f"Frozen evidence file not found: {evidence_path}. Run prepare_evidence.py first.")

    with open(evidence_path, "r", encoding="utf-8") as f:
        evidence_bundle = json.load(f)

    snapshots = evidence_bundle["snapshots"]
    ordered_ids = [s["test_id"] for s in snapshots]

    prompt_defs = {v: get_prompt_version(v) for v in versions}

    print("=" * 60)
    print("Ain't Cappin — Milestone 3 Prompt Evaluation")
    print("Environment: Local")
    print(f"Embedding mode (from snapshot): {evidence_bundle.get('actual_embedding_mode')}")
    print(f"Embedding model: {evidence_bundle.get('embedding_model')}")
    print(f"Gemini model (fixed): {model_name}")
    print(f"Prompt versions: {', '.join(v.upper() for v in versions)}")
    print(f"Total claims: {len(snapshots)}")
    print("=" * 60)

    # Save experiment configuration
    output_dir.mkdir(parents=True, exist_ok=True)
    experiment_config = {
        "experiment_date_utc": datetime.now(timezone.utc).isoformat(),
        "git_commit": _get_git_commit(),
        "gemini_model": model_name,
        "temperature": 0.1,
        "response_mime_type": "application/json",
        "requested_embedding_mode": embedding_mode,
        "actual_embedding_mode": evidence_bundle.get("actual_embedding_mode"),
        "embedding_model": evidence_bundle.get("embedding_model"),
        "dataset": evidence_bundle.get("dataset"),
        "evidence_file": str(evidence_path.relative_to(BACKEND_ROOT)),
        "prompt_versions": {
            v: {
                "version": prompt_defs[v].version,
                "prompt_hash": prompt_defs[v].prompt_hash,
                "origin": prompt_defs[v].origin,
            }
            for v in versions
        },
        "total_claims": len(snapshots),
        "evaluation_script": "scripts/evaluate_prompts.py",
    }
    with open(output_dir / "experiment_config.json", "w", encoding="utf-8") as f:
        json.dump(experiment_config, f, indent=2)

    results_by_version: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for v in versions:
        out_path = output_dir / f"{v}_outputs.json"
        results_by_version[v] = _load_existing_outputs(out_path) if resume else {}

    for idx, snap in enumerate(snapshots):
        test_id = snap["test_id"]
        claim = snap["claim"]
        print(f"\n[{test_id}] Claim: {claim}")
        print(f"[{test_id}] Context hash: {snap['context_hash']} | Passages: {snap['retrieved_passage_count']}")

        # Reconstruct RAGContext from frozen snapshot
        passages = []
        for p in snap["passages"]:
            chunk = DocumentChunk(
                chunk_id=p["chunk_id"],
                document_url=p["url"],
                document_title=p["source_title"],
                domain=p["domain"],
                text=p["text"],
            )
            passages.append(
                RetrievedPassage(
                    chunk=chunk,
                    score=p["relevance_score"],
                    perspective=p["perspective"],
                )
            )
        rag_context = RAGContext(
            claim=claim,
            passages=passages,
            formatted_context=snap["formatted_context"],
            unique_sources=snap["unique_sources"],
        )

        # Rotate prompt order per test case to reduce request-order bias
        rotated_versions = versions[idx % len(versions):] + versions[:idx % len(versions)]

        for v in rotated_versions:
            existing = results_by_version[v].get(test_id)
            if resume and existing and existing.get("valid_gemini_assessment"):
                print(
                    f"[{test_id}][{v.upper()}] Resumed cached Gemini assessment -> {existing.get('preliminary_verdict')} ({existing.get('latency_seconds')}s)"
                )
                continue

            print(f"[{test_id}][{v.upper()}] Gemini assessment started (model={model_name})")
            exec_res = None
            retries_used = 0
            for attempt in range(max_retries + 1):
                exec_res = await rag_service.evaluate_with_prompt(
                    rag_context=rag_context,
                    prompt_version=v,
                    model_name=model_name,
                    allow_fallback=False,
                    timeout_seconds=30.0,
                )
                if exec_res.assessment is not None and exec_res.json_valid:
                    break
                retries_used = attempt + 1
                if attempt < max_retries:
                    backoff = min(15.0, (attempt + 1) * 3.0)
                    print(
                        f"[{test_id}][{v.upper()}] Retry {retries_used}/{max_retries} in {backoff:.1f}s ({exec_res.error_message})"
                    )
                    await asyncio.sleep(backoff)

            assert exec_res is not None
            schema_check = _check_objective_schema(exec_res.parsed_json)
            citation_check = _validate_citation_membership(exec_res.parsed_json, snap["unique_sources"])
            valid_gemini = (
                exec_res.assessment is not None
                and exec_res.json_valid
                and not exec_res.used_fallback
            )

            preliminary_verdict = (
                exec_res.assessment.preliminary_verdict if exec_res.assessment else "UNAVAILABLE"
            )
            record = {
                "test_id": test_id,
                "claim": claim,
                "category": snap.get("category"),
                "expected_verdict": snap.get("expected_verdict"),
                "context_hash": snap["context_hash"],
                "prompt_version": v,
                "prompt_hash": exec_res.prompt_hash,
                "requested_model": model_name,
                "actual_model": exec_res.actual_model,
                "valid_gemini_assessment": valid_gemini,
                "used_fallback": exec_res.used_fallback,
                "fallback_reason": exec_res.fallback_reason,
                "preliminary_verdict": preliminary_verdict,
                "reasoning": exec_res.assessment.reasoning if exec_res.assessment else None,
                "supporting_citations": exec_res.assessment.supporting_citations if exec_res.assessment else [],
                "contradictory_citations": exec_res.assessment.contradictory_citations if exec_res.assessment else [],
                "is_insufficient_evidence": exec_res.assessment.is_insufficient_evidence if exec_res.assessment else None,
                "evidence_coverage_score": exec_res.assessment.evidence_coverage_score if exec_res.assessment else None,
                "json_valid": exec_res.json_valid,
                "schema_check": schema_check,
                "citation_check": citation_check,
                "latency_seconds": exec_res.latency_seconds,
                "retries_used": retries_used,
                "usage_metadata": exec_res.usage_metadata,
                "error_message": exec_res.error_message,
                "raw_response_text": exec_res.raw_response_text,
                "parsed_json": exec_res.parsed_json,
            }

            results_by_version[v][test_id] = record
            _save_outputs(
                output_dir / f"{v}_outputs.json",
                v,
                prompt_defs[v].prompt_hash,
                model_name,
                results_by_version[v],
                ordered_ids,
            )

            print(
                f"[{test_id}][{v.upper()}] Preliminary verdict: {preliminary_verdict} | "
                f"Latency: {exec_res.latency_seconds:.2f}s | JSON: {'VALID' if exec_res.json_valid else 'INVALID'} | "
                f"Citations OK: {citation_check['valid']}"
            )

            if delay_seconds > 0:
                await asyncio.sleep(delay_seconds)

    print("\n" + "=" * 60)
    print("Evaluation Run Complete — Summary")
    for v in versions:
        items = list(results_by_version[v].values())
        valid_count = sum(1 for r in items if r.get("valid_gemini_assessment"))
        json_ok = sum(1 for r in items if r.get("json_valid"))
        cit_ok = sum(1 for r in items if r.get("citation_check", {}).get("valid"))
        print(f"  {v.upper()}: valid_gemini={valid_count}/{len(snapshots)}, json_valid={json_ok}/{len(snapshots)}, citations_ok={cit_ok}/{len(snapshots)}")
    print("=" * 60)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate prompt versions against frozen evidence.")
    parser.add_argument("--versions", nargs="+", default=["v1", "v2", "v3", "v4"])
    parser.add_argument("--embedding", choices=["sentence-transformer", "lightweight"], default="sentence-transformer")
    parser.add_argument("--reuse-evidence", action="store_true", help="Reuse frozen_evidence.json (required for controlled mode).")
    parser.add_argument("--resume", action="store_true", help="Resume from previously saved valid assessments.")
    parser.add_argument("--model", default="gemini-2.5-flash", help="Fixed Gemini model name.")
    parser.add_argument("--evidence-file", default=None, help="Optional custom frozen evidence file path.")
    parser.add_argument("--output-dir", default=None, help="Optional output directory relative to backend root.")
    parser.add_argument("--max-retries", type=int, default=2)
    parser.add_argument("--delay", type=float, default=1.0, help="Delay between Gemini calls in seconds.")
    args = parser.parse_args()

    subdir = "transformer" if args.embedding == "sentence-transformer" else "lightweight"
    evidence_path = (
        BACKEND_ROOT / args.evidence_file
        if args.evidence_file
        else BACKEND_ROOT / "evaluation" / "milestone3" / subdir / "frozen_evidence.json"
    )
    output_dir = (
        BACKEND_ROOT / args.output_dir
        if args.output_dir
        else BACKEND_ROOT / "evaluation" / "milestone3" / subdir
    )

    asyncio.run(
        run_evaluation(
            versions=args.versions,
            embedding_mode=args.embedding,
            evidence_path=evidence_path,
            output_dir=output_dir,
            model_name=args.model,
            resume=args.resume,
            max_retries=args.max_retries,
            delay_seconds=args.delay,
        )
    )


if __name__ == "__main__":
    main()
