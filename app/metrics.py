"""Compare investigation outcomes separately from execution costs."""

import numpy as np
import pandas as pd


def _jaccard(groups: list[set]) -> float:
    union = set.union(*groups)
    return len(set.intersection(*groups)) / len(union) if union else 1.0


def compare(runs: list[dict]) -> dict:
    """Return JSON-safe agreement measures; null means not comparable."""
    fields = ("review_priority", "recommended_route", "human_review_required")
    agreement = {f"{field}_agreement": None for field in fields}
    agreement.update(
        evidence_jaccard=None,
        missing_evidence_jaccard=None,
        policy_citation_jaccard=None,
    )
    columns = ["elapsed_ms", "tool_count", "llm_count", "tokens"]
    results = [run["result"] for run in runs]
    comparable = len(results) >= 2 and all(results)
    frame = pd.DataFrame(runs if comparable else [], columns=columns, dtype=float)
    means = frame.mean()
    agreement["metrics"] = {
        f"mean_{key}": float(value) if np.isfinite(value) else None for key, value in means.items()
    }
    agreement["outcomes"] = [
        {
            "framework": run.get("framework"),
            "validated": bool(r),
            "evidence_count": len(r["evidence_ids"]) if r else None,
            "missing": r["missing_evidence"] if r else None,
            "policy_coverage": bool(r["policy_citations"]) if r else None,
            "requires_review": r["human_review_required"] if r else None,
            "error": run.get("error"),
            "retryable": run.get("retryable", False),
        }
        for run, r in zip(runs, results, strict=True)
    ]
    agreement["comparable"] = comparable
    if comparable:
        for field in fields:
            agreement[f"{field}_agreement"] = len({r[field] for r in results}) == 1
        evidence = [set(r["evidence_ids"]) for r in results]
        agreement["evidence_jaccard"] = _jaccard(evidence)
        agreement["missing_evidence_jaccard"] = _jaccard(
            [set(r["missing_evidence"]) for r in results]
        )
        agreement["policy_citation_jaccard"] = _jaccard(
            [{c["chunk_id"] for c in r["policy_citations"]} for r in results]
        )
    return agreement
