"""Compare independently persisted runs, not just the agreement summary."""

import pytest


@pytest.mark.parametrize("case_id", [f"BFS-FRD-{n}" for n in range(1001, 1011)])
def test_framework_parity(client, headers, case_id):
    auth = headers("analyst")
    response = client.post(f"/api/v1/cases/{case_id}/compare", headers=auth)
    assert response.status_code in (200, 201), response.text
    comparison = response.json()
    assert comparison["comparison_id"]
    agreement = comparison["agreement"]
    assert isinstance(agreement, dict) and agreement
    assert all(value is not False for value in agreement.values())
    runs = comparison["runs"]
    assert len(runs) == 2
    assert {run["framework"] for run in runs} == {"langgraph", "google_adk"}
    assert runs[0]["run_id"] != runs[1]["run_id"]
    reports = []
    for run in runs:
        assert run["case_id"] == case_id
        assert run["llm_mode"]
        status = run["status"].lower()
        assert status == "pending_human_review"
        assert run["tool_count"] == 6
        assert run["llm_count"] == 0
        assert run["comparison_id"] == comparison["comparison_id"]
        assert run["snapshot_hash"] == runs[0]["snapshot_hash"]
        assert run["policy_version"] == runs[0]["policy_version"]
        url = f"/api/v1/investigations/{run['run_id']}/result"
        response = client.get(url, headers=auth)
        assert response.status_code == 200, response.text
        report = response.json()
        assert report["case_id"] == case_id
        assert report["human_review_required"] is True
        assert report["review_priority"] and report["recommended_route"]
        if case_id == "BFS-FRD-1007":
            assert not report["policy_citations"]
            assert report["abstention_reason"]
        else:
            assert report["policy_citations"]
        if case_id == "BFS-FRD-1008":
            assert report["missing_evidence"]
            assert "EV-TXN-1008" not in report["evidence_ids"]
        reports.append(report)

    assert runs[0]["status"] == runs[1]["status"]
    for key in (
        "observed_indicators",
        "review_priority",
        "recommended_route",
        "human_review_required",
        "policy_citations",
        "missing_evidence",
        "evidence_ids",
    ):
        assert reports[0][key] == reports[1][key], key
