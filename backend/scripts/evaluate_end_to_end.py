"""End-to-end application evaluation script against local or deployed FastAPI backend."""

import argparse
import asyncio
import csv
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
import httpx

BACKEND_ROOT = Path(__file__).resolve().parent.parent
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))


async def evaluate_e2e(
    base_url: Optional[str],
    label: str,
    dataset_path: Path,
    in_process: bool = False,
) -> Dict[str, Any]:
    with open(dataset_path, "r", encoding="utf-8") as f:
        test_cases: List[Dict[str, Any]] = json.load(f)

    if in_process:
        from app.main import app
        client = httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://testserver", timeout=60.0)
    else:
        assert base_url, "--base-url is required unless --in-process is set"
        client = httpx.AsyncClient(base_url=base_url.rstrip("/"), timeout=60.0)

    print("=" * 60)
    print(f"Ain't Cappin — End-to-End Evaluation ({label})")
    print(f"Target: {'in-process ASGI' if in_process else base_url}")
    print(f"Dataset: {dataset_path}")
    print("=" * 60)

    results: List[Dict[str, Any]] = []
    passed = 0

    async with client:
        # Check health first
        health_resp = await client.get("/health")
        health_data = health_resp.json() if health_resp.status_code == 200 else {}
        print(f"[HEALTH] HTTP {health_resp.status_code} -> {health_data}")

        for case in test_cases:
            tid = case["id"]
            claim = case["claim"]
            category = case.get("category", "normal")
            expected = case.get("expected_verdict")

            t0 = time.perf_counter()
            resp = await client.post("/api/v1/fact-check", json={"claim": claim, "language": "en"})
            elapsed = round(time.perf_counter() - t0, 3)

            if category == "invalid":
                ok = resp.status_code == 422
                body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {"raw": resp.text}
                if ok:
                    passed += 1
                row = {
                    "test_id": tid,
                    "claim": claim,
                    "category": category,
                    "expected_result": "HTTP 422 validation error",
                    "http_status": resp.status_code,
                    "final_verdict": "REJECTED_422" if ok else body.get("verdict", "UNEXPECTED"),
                    "confidence_score": None,
                    "embedding_model": None,
                    "rag_prompt_version": None,
                    "llm_model": None,
                    "sources_count": 0,
                    "response_time_s": elapsed,
                    "pass_fail": "Pass" if ok else "Fail",
                    "raw_response": body,
                }
                results.append(row)
                print(f"[{tid}] HTTP {resp.status_code} | Validation {'PASS' if ok else 'FAIL'} | {elapsed:.2f}s")
                continue

            body = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {"raw": resp.text}
            verdict = body.get("verdict")
            meta = body.get("processing_metadata") or {}
            conf = (body.get("confidence") or {}).get("score")

            # Evaluate expected behavior
            if resp.status_code == 200 and verdict == expected:
                ok = True
            elif resp.status_code == 200 and verdict == "Unverified" and expected in ("True", "False"):
                # Note mismatch with expected real-world verdict separately
                ok = False
            else:
                ok = False

            if ok:
                passed += 1

            row = {
                "test_id": tid,
                "claim": claim,
                "category": category,
                "expected_result": expected,
                "http_status": resp.status_code,
                "final_verdict": verdict,
                "confidence_score": conf,
                "embedding_model": meta.get("embedding_model"),
                "rag_prompt_version": meta.get("rag_prompt_version"),
                "llm_model": meta.get("llm_model"),
                "sources_count": len(body.get("sources") or []),
                "response_time_s": elapsed,
                "pass_fail": "Pass" if ok else "Fail",
                "raw_response": body,
            }
            results.append(row)
            print(
                f"[{tid}] HTTP {resp.status_code} | Verdict={verdict} (exp={expected}) | "
                f"Conf={conf} | Embed={meta.get('embedding_model')} | Prompt={meta.get('rag_prompt_version')} | "
                f"{elapsed:.2f}s -> {'PASS' if ok else 'FAIL'}"
            )

    out_dir = BACKEND_ROOT / "evaluation" / "milestone3" / "end_to_end"
    out_dir.mkdir(parents=True, exist_ok=True)
    safe_label = label.replace("-", "_")

    json_path = out_dir / f"{safe_label}_results.json"
    csv_path = out_dir / f"{safe_label}_results.csv"

    summary_payload = {
        "label": label,
        "evaluated_at_utc": datetime.now(timezone.utc).isoformat(),
        "total_cases": len(results),
        "passed": passed,
        "results": results,
    }
    json_path.write_text(json.dumps(summary_payload, indent=2, ensure_ascii=False), encoding="utf-8")

    csv_fields = [k for k in results[0].keys() if k != "raw_response"]
    with open(csv_path, "w", encoding="utf-8", newline="") as f_csv:
        writer = csv.DictWriter(f_csv, fieldnames=csv_fields)
        writer.writeheader()
        for r in results:
            writer.writerow({k: r[k] for k in csv_fields})

    # Mirror local-lightweight into lightweight/local_results.*
    if label == "local-lightweight":
        lw_dir = BACKEND_ROOT / "evaluation" / "milestone3" / "lightweight"
        lw_dir.mkdir(parents=True, exist_ok=True)
        (lw_dir / "local_results.json").write_text(json_path.read_text(encoding="utf-8"), encoding="utf-8")
        (lw_dir / "local_results.csv").write_text(csv_path.read_text(encoding="utf-8"), encoding="utf-8")

    print(f"\nSaved E2E results: {json_path} & {csv_path} ({passed}/{len(results)} passed)")
    return summary_payload


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Milestone 3 end-to-end application evaluation.")
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--label", default="local-transformer")
    parser.add_argument("--dataset", default="evaluation/milestone3/test_cases.json")
    parser.add_argument("--in-process", action="store_true", help="Run directly against FastAPI ASGI app in-process.")
    args = parser.parse_args()

    asyncio.run(evaluate_e2e(args.base_url, args.label, BACKEND_ROOT / args.dataset, args.in_process))


if __name__ == "__main__":
    main()
