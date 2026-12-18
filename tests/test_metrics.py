import csv
import json

import httpx
import pytest

from app.metrics import compare
from scripts import run_comparison


def run(framework, tokens=None):
    return {
        "run_id": f"run-{framework}",
        "case_id": "BFS-FRD-1001",
        "framework": framework,
        "status": "completed",
        "llm_mode": "mock",
        "elapsed_ms": 10,
        "tool_count": 2,
        "llm_count": 1,
        "tokens": tokens,
        "result": {
            "evidence_ids": ["a", "b"],
            "missing_evidence": [],
            "review_priority": "high",
            "recommended_route": "review",
            "human_review_required": True,
            "policy_citations": [{"chunk_id": "p1"}],
        },
    }


def test_overlap_and_costs():
    left, right = run("langgraph"), run("adk", 12)
    right["elapsed_ms"] = 15
    right["result"].update(
        evidence_ids=["b", "a", "a"],
        policy_citations=[{"chunk_id": "p1"}, {"chunk_id": "p2"}],
        review_priority="low",
    )
    result = compare([left, right])
    json.dumps(result, allow_nan=False)
    assert result["comparable"]
    assert result["evidence_jaccard"] == 1
    assert result["missing_evidence_jaccard"] == 1
    assert result["policy_citation_jaccard"] == 0.5
    assert result["review_priority_agreement"] is False
    assert result["recommended_route_agreement"] is True
    assert result["human_review_required_agreement"] is True
    assert result["metrics"]["mean_elapsed_ms"] == 12.5
    assert result["metrics"]["mean_tokens"] == 12


@pytest.mark.parametrize("runs", [[], [run("adk")], [run("adk"), {"result": None}]])
def test_missing_results_do_not_imply_agreement(runs):
    result = compare(runs)
    json.dumps(result, allow_nan=False)
    assert not result["comparable"]
    assert result["evidence_jaccard"] is None
    assert result["metrics"]["mean_tokens"] is None


def test_offline_export(monkeypatch, tmp_path):
    runs = [run("langgraph"), run("adk")]
    payload = {"comparison_id": "pair", "runs": runs, "agreement": compare(runs)}

    def respond(request):
        assert request.method == "POST"
        if request.url.path == "/api/v1/auth/login":
            credentials = {"username": "analyst", "password": "pw"}
            assert json.loads(request.content) == credentials
            return httpx.Response(200, json={"access_token": "test-token"})
        assert request.url.path == "/api/v1/cases/BFS-FRD-1001/compare"
        assert request.headers["Authorization"] == "Bearer test-token"
        return httpx.Response(200, json=payload)

    transport = httpx.MockTransport(respond)
    client = httpx.Client(base_url=run_comparison.API, transport=transport)
    monkeypatch.setattr(httpx, "Client", lambda **kwargs: client)
    monkeypatch.setattr(run_comparison, "getpass", lambda prompt: "pw")
    data = run_comparison.request_comparison("BFS-FRD-1001")
    run_comparison.write_reports(data, tmp_path)
    assert json.loads((tmp_path / "comparison_pair.json").read_text()) == payload
    with (tmp_path / "comparison_pair.csv").open(newline="") as file:
        frameworks = [row["framework"] for row in csv.DictReader(file)]
        assert frameworks == ["langgraph", "adk"]
    assert "run-adk" in (tmp_path / "comparison_pair.md").read_text()
