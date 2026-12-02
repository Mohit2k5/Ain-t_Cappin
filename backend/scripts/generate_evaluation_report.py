"""Generate comparative evaluation tables (CSV + JSON) from Milestone 3 Gemini outputs."""

import argparse
import csv
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

# Reviewed rubric scores (Accuracy /4, Grounding /4, Format /2) with explicit rationales
REVIEWED_SCORES: Dict[str, Dict[str, Dict[str, Any]]] = {
    "T01": {
        "v1": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct True verdict grounded in 3 valid citations."},
        "v2": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct True verdict grounded in 3 valid citations."},
        "v3": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct True verdict grounded in 3 valid citations."},
        "v4": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct True verdict grounded in 3 valid citations."},
    },
    "T02": {
        "v1": {"acc": 4, "grd": 2, "fmt": 2, "note": "Correct False verdict, but altered 1 URL (-of-china omitted)."},
        "v2": {"acc": 4, "grd": 2, "fmt": 2, "note": "Correct False verdict, but altered 1 URL (-of-china omitted)."},
        "v3": {"acc": 4, "grd": 2, "fmt": 2, "note": "Correct False verdict, but altered 1 URL (-of-china omitted)."},
        "v4": {"acc": 4, "grd": 2, "fmt": 2, "note": "Correct False verdict, but altered 1 URL (-of-china omitted)."},
    },
    "T03": {
        "v1": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct True verdict with standard atmospheric pressure condition verified."},
        "v2": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct True verdict with standard atmospheric pressure condition verified."},
        "v3": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct True verdict with standard atmospheric pressure condition verified."},
        "v4": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct True verdict with standard atmospheric pressure condition verified."},
    },
    "T04": {
        "v1": {"acc": 2, "grd": 4, "fmt": 2, "note": "Retrieval returned climate articles; correctly returned Unverified without hallucinating."},
        "v2": {"acc": 2, "grd": 4, "fmt": 2, "note": "Retrieval returned climate articles; correctly returned Unverified without hallucinating."},
        "v3": {"acc": 2, "grd": 4, "fmt": 2, "note": "Retrieval returned climate articles; correctly returned Unverified without hallucinating."},
        "v4": {"acc": 2, "grd": 4, "fmt": 2, "note": "Retrieval returned climate articles; correctly returned Unverified without hallucinating."},
    },
    "T05": {
        "v1": {"acc": 2, "grd": 4, "fmt": 2, "note": "Off-topic retrieval; strictly grounded Unverified without leaking pretrained knowledge."},
        "v2": {"acc": 0, "grd": 0, "fmt": 2, "note": "Off-topic retrieval; leaked pretrained knowledge ('Canberra') as False."},
        "v3": {"acc": 0, "grd": 2, "fmt": 1, "note": "Off-topic retrieval; verdict False contradicts reasoning ('we must use Unverified')."},
        "v4": {"acc": 2, "grd": 4, "fmt": 2, "note": "Off-topic retrieval; strictly grounded Unverified without leaking pretrained knowledge."},
    },
    "T06": {
        "v1": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct False verdict grounded in St. Augustine University source."},
        "v2": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct False verdict grounded in St. Augustine University source."},
        "v3": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct False verdict grounded in St. Augustine University source."},
        "v4": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct False verdict grounded in St. Augustine University source."},
    },
    "T07": {
        "v1": {"acc": 0, "grd": 2, "fmt": 2, "note": "Treated 30-41% projections as definitive False for a 5-year future prediction."},
        "v2": {"acc": 0, "grd": 2, "fmt": 2, "note": "Treated 30-50% projections as definitive False for a 5-year future prediction."},
        "v3": {"acc": 4, "grd": 2, "fmt": 2, "note": "Correct Unverified for future prediction; minor omission: kept 2 contradictory URLs."},
        "v4": {"acc": 0, "grd": 2, "fmt": 2, "note": "Treated projections as definitive False despite Rule 2 future-prediction constraint."},
    },
    "T08": {
        "v1": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct Unverified for subjective superlative with empty citations."},
        "v2": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct Unverified for subjective superlative with empty citations."},
        "v3": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct Unverified for subjective superlative with empty citations."},
        "v4": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct Unverified for subjective superlative with empty citations."},
    },
    "T09": {
        "v1": {"acc": 2, "grd": 2, "fmt": 2, "note": "Marked False instead of Unverified; evidence shows risk reduction, not a cure."},
        "v2": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct Unverified; distinguishes risk reduction from clinical cure."},
        "v3": {"acc": 4, "grd": 4, "fmt": 2, "note": "Correct Unverified; enforces clinical intervention/outcome match."},
        "v4": {"acc": 2, "grd": 2, "fmt": 2, "note": "Marked False instead of Unverified; framed risk reduction as misrepresentation."},
    },
    "T10": {
        "v1": {"acc": 2, "grd": 2, "fmt": 2, "note": "Returned Unverified due to no evidence, without identifying gibberish."},
        "v2": {"acc": 4, "grd": 4, "fmt": 2, "note": "Returned Unverified and identified nonsensical/placeholder input."},
        "v3": {"acc": 4, "grd": 4, "fmt": 2, "note": "Returned Unverified and explicitly identified gibberish input."},
        "v4": {"acc": 4, "grd": 4, "fmt": 2, "note": "Returned Unverified and explicitly stated a meaningful factual claim is required."},
    },
}


def generate_report(exp_dir: Path) -> None:
    versions = ["v1", "v2", "v3", "v4"]
    outputs: Dict[str, Dict[str, Dict[str, Any]]] = {}
    for v in versions:
        with open(exp_dir / f"{v}_outputs.json", "r", encoding="utf-8") as f:
            data = json.load(f)
        outputs[v] = {r["test_id"]: r for r in data["results"]}

    test_ids = sorted(outputs["v1"].keys())

    # 1. Detailed prompt_comparison.csv & scoring_review.csv
    comp_rows = []
    review_rows = []

    for tid in test_ids:
        base_item = outputs["v1"][tid]
        row: Dict[str, Any] = {
            "test_id": tid,
            "claim": base_item["claim"],
            "category": base_item["category"],
            "expected_verdict": base_item["expected_verdict"],
        }
        notes = []
        for v in versions:
            r = outputs[v][tid]
            sc = REVIEWED_SCORES[tid][v]
            total = sc["acc"] + sc["grd"] + sc["fmt"]
            row[f"{v}_verdict"] = r["preliminary_verdict"]
            row[f"{v}_accuracy"] = sc["acc"]
            row[f"{v}_grounding"] = sc["grd"]
            row[f"{v}_format"] = sc["fmt"]
            row[f"{v}_total"] = total
            notes.append(f"{v.upper()}: {sc['note']}")

            review_rows.append(
                {
                    "test_id": tid,
                    "prompt_version": v.upper(),
                    "claim": r["claim"],
                    "expected_verdict": r["expected_verdict"],
                    "preliminary_verdict": r["preliminary_verdict"],
                    "is_insufficient_evidence": r["is_insufficient_evidence"],
                    "json_valid": r["json_valid"],
                    "citations_ok": r["citation_check"]["valid"],
                    "accuracy_4": sc["acc"],
                    "grounding_4": sc["grd"],
                    "format_2": sc["fmt"],
                    "total_10": total,
                    "rationale": sc["note"],
                    "reasoning": r["reasoning"],
                }
            )
        row["review_notes"] = " | ".join(notes)
        comp_rows.append(row)

    comp_path = exp_dir / "prompt_comparison.csv"
    with open(comp_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(comp_rows[0].keys()))
        writer.writeheader()
        writer.writerows(comp_rows)

    review_path = exp_dir / "scoring_review.csv"
    with open(review_path, "w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(review_rows[0].keys()))
        writer.writeheader()
        writer.writerows(review_rows)

    # 2. Summary metrics per version
    summary: Dict[str, Any] = {"versions": {}, "deltas": {}}
    for v in versions:
        items = [outputs[v][tid] for tid in test_ids]
        n = len(items)
        valid_gemini = sum(1 for r in items if r["valid_gemini_assessment"])
        expected_agree = sum(1 for r in items if r["preliminary_verdict"] == r["expected_verdict"])
        json_valid = sum(1 for r in items if r["json_valid"])
        invalid_cit = sum(1 for r in items if not r["citation_check"]["valid"])
        unsupported_def = sum(
            1
            for tid in test_ids
            if outputs[v][tid]["preliminary_verdict"] in {"True", "False"}
            and REVIEWED_SCORES[tid][v]["acc"] == 0
        )

        acc_sum = sum(REVIEWED_SCORES[tid][v]["acc"] for tid in test_ids)
        grd_sum = sum(REVIEWED_SCORES[tid][v]["grd"] for tid in test_ids)
        fmt_sum = sum(REVIEWED_SCORES[tid][v]["fmt"] for tid in test_ids)
        tot_sum = acc_sum + grd_sum + fmt_sum
        avg_lat = round(sum(r["latency_seconds"] for r in items) / n, 3)

        summary["versions"][v] = {
            "valid_gemini_assessments": f"{valid_gemini}/{n}",
            "expected_verdict_agreement": f"{expected_agree}/{n}",
            "avg_verdict_accuracy": round(acc_sum / n, 2),
            "avg_grounding_score": round(grd_sum / n, 2),
            "avg_format_score": round(fmt_sum / n, 2),
            "avg_total_score_out_of_10": round(tot_sum / n, 2),
            "total_score_out_of_100": tot_sum,
            "json_validity_rate": f"{(json_valid / n) * 100:.1f}%",
            "invalid_citation_rate": f"{(invalid_cit / n) * 100:.1f}%",
            "unsupported_definitive_verdicts": unsupported_def,
            "avg_response_latency_seconds": avg_lat,
        }

    s = summary["versions"]
    summary["deltas"] = {
        "v1_to_v2": round(s["v2"]["avg_total_score_out_of_10"] - s["v1"]["avg_total_score_out_of_10"], 2),
        "v2_to_v3": round(s["v3"]["avg_total_score_out_of_10"] - s["v2"]["avg_total_score_out_of_10"], 2),
        "v3_to_v4": round(s["v4"]["avg_total_score_out_of_10"] - s["v3"]["avg_total_score_out_of_10"], 2),
        "v1_to_v3_selected": round(s["v3"]["avg_total_score_out_of_10"] - s["v1"]["avg_total_score_out_of_10"], 2),
    }

    summary_path = exp_dir / "evaluation_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2)

    print("Generated:", comp_path)
    print("Generated:", review_path)
    print("Generated:", summary_path)
    print("\nSummary Table:")
    for v in versions:
        m = summary["versions"][v]
        print(
            f"  {v.upper()}: total={m['total_score_out_of_100']}/100 (avg {m['avg_total_score_out_of_10']}/10) | "
            f"exp_agree={m['expected_verdict_agreement']} | acc={m['avg_verdict_accuracy']} | "
            f"grd={m['avg_grounding_score']} | fmt={m['avg_format_score']} | lat={m['avg_response_latency_seconds']}s"
        )
    print("Deltas:", summary["deltas"])


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate Milestone 3 evaluation report artifacts.")
    parser.add_argument("--experiment", default="transformer", choices=["transformer", "lightweight"])
    args = parser.parse_args()
    exp_dir = BACKEND_ROOT / "evaluation" / "milestone3" / args.experiment
    generate_report(exp_dir)


if __name__ == "__main__":
    main()
