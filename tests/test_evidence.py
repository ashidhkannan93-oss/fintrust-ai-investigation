import json
from pathlib import Path
from datetime import datetime
from unittest.mock import call, patch

import pytest
from pydantic import ValidationError

from app.evidence import Evidence

ROOT = Path(__file__).resolve().parents[1] / "data" / "fixtures"
TOOLS = [
    ("transaction", "transactions", "transaction_id", "get_transaction_details"),
    ("device", "devices", "transaction_id", "get_device_details"),
    ("authentication", "authentication_events", "transaction_id", "get_authentication_evidence"),
    ("history", "dispute_history", "customer_id", "get_customer_dispute_history"),
    ("confirmation", "customer_confirmations", "case_id", "get_customer_confirmations"),
]


def rows(name):
    return json.loads((ROOT / f"{name}.json").read_text(encoding="utf-8"))


def snapshot(number):
    case = next(c for c in rows("cases") if c["case_id"] == f"BFS-FRD-{number}")
    result = {"case": case}
    for source, dataset, key, _ in TOOLS:
        result[source] = next((r for r in rows(dataset) if r[key] == case[key]), None)
    return result


@pytest.mark.parametrize("source,dataset,key,method", TOOLS)
def test_case_scoped_tools(source, dataset, key, method):
    data = snapshot(1001)
    target = data["case"][key]
    lookup = getattr(Evidence(data), method)
    assert lookup(**{key: target}) == data[source]
    assert set(lookup(snapshot(1002)["case"][key])) == {"error"}
    for invalid in (None, 123, target + " ", target.encode()):
        with pytest.raises(ValidationError):
            lookup(invalid)
    data[source] = snapshot(1002)[source]
    assert set(getattr(Evidence(data), method)(target)) == {"error"}


def test_owner_check_and_copy_isolation():
    data = snapshot(1002)
    evidence = Evidence(data)
    data["transaction"]["customer_id"] = "CUST-1024"
    assert set(Evidence(data).get_transaction_details("TXN-98766")) == {"error"}
    evidence.get_transaction_details("TXN-98766")["duplicate_ids"].clear()
    assert evidence.get_transaction_details("TXN-98766")["duplicate_ids"] == ["TXN-98775"]


def test_missing_records():
    evidence = Evidence(snapshot(1005))
    assert set(evidence.get_device_details("TXN-98769")) == {"error"}
    assert set(evidence.get_authentication_evidence("TXN-98769")) == {"error"}


@patch("app.evidence.sleep")
def test_outage_retry_bound(sleep):
    evidence = Evidence(snapshot(1008))
    with patch.object(evidence, "_read", wraps=evidence._read) as read:
        assert set(evidence.get_transaction_details("TXN-98772")) == {"error"}
        assert read.call_count == 3
        assert sleep.call_args_list == [call(0.01), call(0.02)]


def test_submitted_case_ids():
    data = snapshot(1004)
    for suffix in ("AB12", "Z9" * 16):
        case_id = "BFS-FRD-" + suffix
        data["case"]["case_id"] = data["confirmation"]["case_id"] = case_id
        assert Evidence(data).get_customer_confirmations(case_id) == data["confirmation"]
    for suffix in ("A12", "A" * 33, "a123", "AB-2"):
        with pytest.raises(ValidationError):
            Evidence(data).get_customer_confirmations("BFS-FRD-" + suffix)


def test_source_fields():
    for device in rows("devices"):
        assert {"device_id", "device_type", "associated_location"} <= device.keys()
        assert datetime.fromisoformat(device["event_timestamp"]).tzinfo
    for event in rows("authentication_events"):
        assert event["authentication_status"] in {"confirmed", "not_confirmed"}
        assert event["availability_status"] == "available"
        assert "authentication_method" in event
        if event["authentication_timestamp"] is not None:
            assert datetime.fromisoformat(event["authentication_timestamp"]).tzinfo
    for history in rows("dispute_history"):
        for key in ("previous_disputes", "previous_review_outcomes", "available_timestamps"):
            assert len(history[key]) == history["prior_dispute_count"]
        for timestamp in history["available_timestamps"]:
            assert datetime.fromisoformat(timestamp).tzinfo
    for confirmation in rows("customer_confirmations"):
        if confirmation["verified_confirmation_status"] == "confirmed":
            assert confirmation["confirmation_source"]
            assert datetime.fromisoformat(confirmation["verification_timestamp"]).tzinfo
        else:
            assert confirmation["confirmation_source"] is None
            assert confirmation["verification_timestamp"] is None


def test_fixture_integrity():
    cases = rows("cases")
    assert [c["case_id"] for c in cases] == [f"BFS-FRD-{n}" for n in range(1001, 1011)]
    assert len({c["customer_id"] for c in cases}) == 10
    assert {c["customer_id"] for c in cases} == {c["customer_id"] for c in rows("customers")}
    ids = [r["evidence_id"] for _, dataset, _, _ in TOOLS for r in rows(dataset)]
    assert len(ids) == len(set(ids))
    txns = {r["transaction_id"]: r for r in rows("transactions")}
    for c in cases:
        txn = txns[c["transaction_id"]]
        assert txn["customer_id"] == c["customer_id"]
        for other in txn["duplicate_ids"]:
            for field in ("customer_id", "amount", "currency", "merchant_or_beneficiary"):
                assert txn[field] == txns[other][field]
