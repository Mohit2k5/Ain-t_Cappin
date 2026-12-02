"""Supplementary generalization evaluation (Experiment E2) on unseen cases G01-G10."""

import argparse
import asyncio
import csv
import json
import os
import sys
from pathlib import Path
from typing import List

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from scripts.prepare_evidence import prepare_frozen_evidence
from scripts.evaluate_prompts import run_evaluation


async def run_generalization(versions: List[str], embedding_mode: str, model_name: str, resume: bool) -> None:
    dataset_path = BACKEND_ROOT / "evaluation" / "milestone3" / "generalization_cases.json"
    gen_dir = BACKEND_ROOT / "evaluation" / "milestone3" / "generalization"
    evidence_path = gen_dir / "evidence.json"

    if not evidence_path.exists():
        await prepare_frozen_evidence(dataset_path, evidence_path, embedding_mode)

    await run_evaluation(
        versions=versions,
        embedding_mode=embedding_mode,
        evidence_path=evidence_path,
        output_dir=gen_dir,
        model_name=model_name,
        resume=resume,
        max_retries=2,
        delay_seconds=1.5,
    )

    # Map baseline/final aliases for deliverable clarity
    if len(versions) >= 2:
        base_v, final_v = versions[0], versions[-1]
        base_src = gen_dir / f"{base_v}_outputs.json"
        final_src = gen_dir / f"{final_v}_outputs.json"
        if base_src.exists():
            (gen_dir / "baseline_outputs.json").write_text(base_src.read_text(encoding="utf-8"), encoding="utf-8")
        if final_src.exists():
            (gen_dir / "final_outputs.json").write_text(final_src.read_text(encoding="utf-8"), encoding="utf-8")

        base_data = {r["test_id"]: r for r in json.loads(base_src.read_text(encoding="utf-8"))["results"]}
        final_data = {r["test_id"]: r for r in json.loads(final_src.read_text(encoding="utf-8"))["results"]}

        rows = []
        base_agree = 0
        final_agree = 0
        for tid in sorted(base_data.keys()):
            b = base_data[tid]
            f = final_data[tid]
            if b["preliminary_verdict"] == b["expected_verdict"]:
                base_agree += 1
            if f["preliminary_verdict"] == f["expected_verdict"]:
                final_agree += 1
            rows.append(
                {
                    "test_id": tid,
                    "claim": b["claim"],
                    "category": b["category"],
                    "expected_verdict": b["expected_verdict"],
                    f"{base_v}_verdict": b["preliminary_verdict"],
                    f"{base_v}_citations_ok": b["citation_check"]["valid"],
                    f"{final_v}_verdict": f["preliminary_verdict"],
                    f"{final_v}_citations_ok": f["citation_check"]["valid"],
                    f"{final_v}_reasoning": f["reasoning"],
                }
            )

        with open(gen_dir / "results.csv", "w", encoding="utf-8", newline="") as f_csv:
            writer = csv.DictWriter(f_csv, fieldnames=list(rows[0].keys()))
            writer.writeheader()
            writer.writerows(rows)

        summary = {
            "baseline_version": base_v,
            "final_version": final_v,
            "total_cases": len(rows),
            "baseline_expected_agreement": f"{base_agree}/{len(rows)}",
            "final_expected_agreement": f"{final_agree}/{len(rows)}",
        }
        (gen_dir / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
        print("\nGeneralization Summary:", summary)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run supplementary generalization evaluation.")
    parser.add_argument("--versions", nargs="+", default=["v1", "v3"])
    parser.add_argument("--embedding", choices=["sentence-transformer", "lightweight"], default="sentence-transformer")
    parser.add_argument("--model", default="gemini-2.5-flash")
    parser.add_argument("--resume", action="store_true")
    args = parser.parse_args()

    asyncio.run(run_generalization(args.versions, args.embedding, args.model, args.resume))


if __name__ == "__main__":
    main()
