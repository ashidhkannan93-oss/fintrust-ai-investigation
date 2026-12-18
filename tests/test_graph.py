from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock

import pytest

from app import graph


@pytest.fixture
def stages(monkeypatch, tmp_path):
    monkeypatch.setattr(graph, "CHECKPOINT", str(tmp_path / "runs.sqlite"))
    return {
        name: Mock(return_value={name: True})
        for name in ("intake", "evidence", "risk", "policy", "report")
    }


@pytest.mark.parametrize("decision", ["approve", "reject"])
def test_resume_single_use(stages, decision):
    initial = {"custom": {"items": [None, 42, "£"]}, "__interrupt__": "custom"}
    tools = {"lookup": Mock()}
    paused = graph.execute("run", initial, stages, tools)
    assert paused == {**initial, **dict.fromkeys(stages, True)}
    stages["evidence"].assert_called_once_with({**initial, "intake": True}, tools)
    with pytest.raises(ValueError):
        graph.resume("run", "maybe")
    with pytest.raises(ValueError):
        graph.resume("unknown", decision)
    assert graph.resume("run", decision) == {**paused, "decision": decision}
    assert graph.completed_decision("run") == decision
    with pytest.raises(ValueError):
        graph.resume("run", decision)
    with pytest.raises(ValueError):
        graph.execute("run", {}, stages, {})
    assert all(fn.call_count == 1 for fn in stages.values())


def test_competing_reviews(stages):
    graph.execute("run", {}, stages, {})

    def attempt(choice):
        try:
            return graph.resume("run", choice)["decision"]
        except ValueError:
            return None

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(attempt, ["approve", "reject"]))
    assert results.count(None) == 1


def test_gaps_and_retry(stages):
    stages["evidence"].side_effect = [TimeoutError(), {"missing_evidence": ["log"]}]
    stages["policy"].return_value = {"policy_citations": []}
    result = graph.execute("run", {}, stages, {})
    assert stages["evidence"].call_count == 2
    assert result["review_flags"] == ["evidence_gap", "policy_gap"]
    assert graph.resume("run", "reject")["report"]


@pytest.mark.parametrize(
    "name,update,reason",
    [
        ("intake", {"intake_valid": False}, "invalid_intake"),
        ("risk", {"validation_errors": ["bad"]}, "validation_failure"),
    ],
)
def test_block_invalid_review(stages, name, update, reason):
    stages[name].return_value = update
    assert graph.execute("run", {}, stages, {})["review_flags"] == [reason]
    stages["report"].assert_not_called()
    with pytest.raises(ValueError):
        graph.resume("run", "approve")
