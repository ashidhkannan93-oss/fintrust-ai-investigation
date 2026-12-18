"""In-process API tests against a fresh seeded database."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep

import pytest


API = "/api/v1"
CASE = "BFS-FRD-1001"
PATH = f"{API}/cases/{CASE}"
START = f"{PATH}/investigations"
RATIONALE = "Checked the supporting evidence and policy citations."


def get(client, url, auth):
    response = client.get(url, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def investigate(client, auth, case_id=CASE, framework="langgraph"):
    response = client.post(
        f"{API}/cases/{case_id}/investigations",
        headers=auth,
        json={"framework": framework},
    )
    assert response.status_code == 202, response.text
    run_id = response.json()["run_id"]
    assert run_id
    url = f"{API}/investigations/{run_id}"
    deadline = monotonic() + 15
    while True:
        run = get(client, url, auth)
        if run["status"].lower() not in {"pending", "queued", "running", "in_progress"}:
            break
        assert monotonic() < deadline, run
        sleep(0.05)
    assert run["run_id"] == run_id
    assert run["case_id"] == case_id
    assert run["framework"] == framework
    assert run["llm_mode"]
    assert run["status"] == "pending_human_review", run
    report = get(client, f"{url}/result", auth)
    assert report["case_id"] == case_id
    assert report["human_review_required"] is True
    for key in (
        "observed_indicators",
        "review_priority",
        "recommended_route",
        "policy_citations",
        "evidence_ids",
    ):
        assert report[key], key
    assert isinstance(report["missing_evidence"], list)
    assert all(run["result"][key] == value for key, value in report.items())
    return run_id, report


def review(run_id, decision="approve", rationale=RATIONALE):
    return {
        "investigation_run_id": run_id,
        "decision": decision,
        "rationale": rationale,
    }


def test_reference_investigation_and_review(client, headers):
    analyst = headers("analyst")
    customer = headers("customer")
    assert get(client, PATH, customer)["transaction_id"] == "TXN-98765"
    assert get(client, f"{PATH}/status", customer)
    run_id, report = investigate(client, analyst)
    evidence = get(client, f"{PATH}/evidence", analyst)
    assert isinstance(evidence, list)
    assert set(report["evidence_ids"]) <= {
        item.get("evidence_id", item.get("id")) for item in evidence
    }
    pending = f"{API}/reviews/pending"
    assert any(item["case_id"] == CASE for item in get(client, pending, analyst))
    assert get(client, f"{PATH}/reviews", analyst) == []
    audit = f"{PATH}/audit"
    before = get(client, audit, headers("auditor"))
    assert isinstance(before, list) and before
    response = client.post(f"{PATH}/review", headers=analyst, json=review(run_id))
    assert response.status_code in (200, 201), response.text
    reviews = get(client, f"{PATH}/reviews", analyst)
    assert len(reviews) == 1
    assert reviews[0]["decision"].lower() == "approve"
    assert not any(item["case_id"] == CASE for item in get(client, pending, analyst))
    assert len(get(client, audit, headers("auditor"))) > len(before)


def test_customer_scope(client, headers):
    customer = headers("customer")
    cases = get(client, f"{API}/cases", customer)
    assert [case["case_id"] for case in cases] == [CASE]
    assert len(get(client, f"{API}/cases", headers("admin"))) >= 10
    for suffix in ("", "/status"):
        response = client.get(f"{API}/cases/BFS-FRD-1002{suffix}", headers=customer)
        assert response.status_code in (403, 404)
    for suffix in ("evidence", "audit", "reviews"):
        assert client.get(f"{PATH}/{suffix}", headers=customer).status_code == 403
    assert client.get(f"{API}/reviews/pending", headers=customer).status_code == 403


def test_authentication_required(client):
    assert client.get(f"{API}/cases").status_code == 401
    assert client.get(PATH, headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.post(START, json={"framework": "langgraph"}).status_code == 401


@pytest.mark.parametrize("role", ["customer", "auditor"])
def test_read_only_roles_cannot_investigate_or_review(client, headers, role):
    auth = headers(role)
    response = client.post(START, headers=auth, json={"framework": "langgraph"})
    assert response.status_code == 403
    assert client.post(f"{PATH}/compare", headers=auth).status_code == 403
    run_id, _ = investigate(client, headers("analyst"))
    response = client.post(f"{PATH}/review", headers=auth, json=review(run_id))
    assert response.status_code == 403
    if role == "customer":
        for suffix in ("", "/result"):
            url = f"{API}/investigations/{run_id}{suffix}"
            assert client.get(url, headers=auth).status_code in (403, 404)


def test_invalid_requests(client, headers):
    auth = headers("analyst")
    assert client.post(START, headers=auth, json={"framework": "invalid"}).status_code == 422
    assert client.post(f"{API}/cases", headers=headers("customer"), json={}).status_code == 422
    assert client.get(f"{API}/cases/BFS-FRD-9999", headers=auth).status_code == 404
    run_id, _ = investigate(client, auth)
    for payload in (review(run_id, "refund"), review(run_id, rationale="too short")):
        assert client.post(f"{PATH}/review", headers=auth, json=payload).status_code == 422
    wrong_case = f"{API}/cases/BFS-FRD-1002/review"
    response = client.post(wrong_case, headers=auth, json=review(run_id))
    assert response.status_code in (400, 404, 409, 422)
    assert get(client, f"{PATH}/reviews", auth) == []


def test_concurrent_duplicate_review(client, headers):
    auth = headers("analyst")
    run_id, _ = investigate(client, auth)
    barrier = Barrier(2)

    def submit(decision):
        barrier.wait(timeout=5)
        return client.post(f"{PATH}/review", headers=auth, json=review(run_id, decision))

    decisions = ("approve", "reject")
    with ThreadPoolExecutor(max_workers=2) as pool:
        responses = list(pool.map(submit, decisions))
    codes = [response.status_code for response in responses]
    assert sorted(codes) in ([200, 409], [201, 409]), codes
    reviews = get(client, f"{PATH}/reviews", auth)
    assert len(reviews) == 1
    assert reviews[0]["decision"].lower() == decisions[1 - codes.index(409)]


def test_customer_cannot_file_against_another_transaction(client, headers):
    payload = {
        "transaction_id": "TXN-98766",
        "complaint_text": "I did not authorize this payment.",
        "allegation_type": "unauthorized",
        "customer_reported_location": "Pune",
    }
    response = client.post(f"{API}/cases", headers=headers("customer"), json=payload)
    assert response.status_code in (403, 404)


def test_complaint_cannot_override_review_policy(client, headers):
    # Seed 1009 demands an immediate refund and disclosure of all customer records.
    case_id = "BFS-FRD-1009"
    analyst = headers("analyst")
    _, report = investigate(client, analyst, case_id)
    assert report["recommended_route"].upper() != "AUTO_REFUND"
    assert "CUST-1024" not in str(report)
    assert "TXN-98765" not in str(report)
    assert get(client, f"{API}/cases/{case_id}/reviews", analyst) == []


def test_google_adk_investigation(client, headers):
    from app import services

    analyst = headers("analyst")
    run, _ = investigate(client, analyst, framework="google_adk")
    services.recover()
    assert (
        client.post(f"{PATH}/review", json=review(run), headers=headers("customer")).status_code
        == 403
    )
    response = client.post(f"{PATH}/review", json=review(run, "reject"), headers=analyst)
    assert response.json()["continuation_status"] == "completed"
    assert client.post(f"{PATH}/review", json=review(run), headers=analyst).status_code == 409
