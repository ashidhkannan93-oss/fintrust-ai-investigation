"""Local LangGraph investigation with a durable, single-use review interrupt."""

import base64
import json
import sqlite3
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from typing import TypedDict

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from app.config import CHECKPOINT


class Workflow(TypedDict, total=False):
    data: dict
    decision: str
    retry: bool


def _saver():
    return InMemorySaver(serde=JsonPlusSerializer(allowed_msgpack_modules=None))


def _snapshot(saver: InMemorySaver) -> str:
    # Keep the saver’s typed bytes opaque. JSON arrays represent tuple keys.
    def encode(value):
        if isinstance(value, bytes):
            return {"base64": base64.b64encode(value).decode("ascii")}
        raise TypeError(type(value).__name__)

    return json.dumps(
        {
            "storage": saver.storage,
            "blobs": list(saver.blobs.items()),
            "writes": [(k, list(v.items())) for k, v in saver.writes.items()],
        },
        default=encode,
    )


def _restore(payload: str) -> InMemorySaver:
    def decode(value):
        if value.keys() == {"base64"} and isinstance(value["base64"], str):
            return base64.b64decode(value["base64"], validate=True)
        return value

    saved = json.loads(payload, object_hook=decode)
    saver = _saver()
    for thread, namespaces in saved["storage"].items():
        for namespace, records in namespaces.items():
            for key, (checkpoint, metadata, parent) in records.items():
                saver.storage[thread][namespace][key] = (tuple(checkpoint), tuple(metadata), parent)
    for key, blob in saved["blobs"]:
        saver.blobs[tuple(key)] = tuple(blob)
    for key, writes in saved["writes"]:
        for index, (task, channel, value, path) in writes:
            saver.writes[tuple(key)][tuple(index)] = (task, channel, tuple(value), path)
    return saver


def _database():
    Path(CHECKPOINT).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(CHECKPOINT)
    db.execute(
        "CREATE TABLE IF NOT EXISTS graph_runs ("
        "run_id TEXT PRIMARY KEY NOT NULL, pending INTEGER NOT NULL, snapshot TEXT NOT NULL)"
    )
    return db


def _stage(fn, tools):
    def run(state: Workflow):
        data = state["data"]
        try:
            updates = fn(deepcopy(data), tools)
        except (TimeoutError, ConnectionError):
            if state.get("retry"):
                raise
            return {"retry": True}
        if updates.get("recoverable_tool_error"):
            if state.get("retry"):
                raise RuntimeError("Tool retry exhausted")
            return {"retry": True}
        return {"data": {**data, **updates}, "retry": False}

    return run


def _route(name, next_node):
    def route(state: Workflow):
        if state["retry"]:
            return name
        data = state["data"]
        if name == "intake" and (data.get("invalid_intake") or data.get("intake_valid") is False):
            return "invalid_intake"
        if data.get("validation_errors") or data.get("validation_failed"):
            return "validation_failure"
        if name == "evidence" and data.get("missing_evidence"):
            return "evidence_gap"
        if name == "policy" and data.get("policy_citations") == []:
            return "policy_gap"
        return next_node

    return route


def _flag(reason):
    def flag(state: Workflow):
        data = state["data"]
        return {"data": {**data, "review_flags": [*data.get("review_flags", []), reason]}}

    return flag


def _approval(state: Workflow):
    return {"decision": interrupt({"action": "analyst_review"})}


def _finish(state: Workflow):
    return {"data": {**state["data"], "decision": state["decision"]}}


def _build(saver, stages, tools):
    builder = StateGraph(Workflow)
    names = ["intake", "evidence", "risk", "policy", "report"]
    builder.add_edge(START, "intake")
    for name, following in zip(names, names[1:] + ["approval"]):
        builder.add_node(name, _stage(stages.get(name), tools))
        builder.add_conditional_edges(name, _route(name, following))
    for reason, target in (
        ("invalid_intake", END),
        ("evidence_gap", "risk"),
        ("policy_gap", "report"),
        ("validation_failure", END),
    ):
        builder.add_node(reason, _flag(reason))
        builder.add_edge(reason, target)
    builder.add_node("approval", _approval)
    builder.add_conditional_edges(
        "approval", lambda state: state["decision"], ["approve", "reject"]
    )
    for choice in ("approve", "reject"):
        builder.add_node(choice, _finish)
        builder.add_edge(choice, END)
    return builder.compile(checkpointer=saver)


def execute(run_id: str, initial: dict, stages: dict, tools: dict) -> dict:
    """Run specialists once and commit the paused or terminal checkpoint."""
    saver = _saver()
    graph = _build(saver, stages, tools)
    config = {"configurable": {"thread_id": run_id}}
    with closing(_database()) as db, db:
        if db.execute("SELECT 1 FROM graph_runs WHERE run_id=?", (run_id,)).fetchone():
            raise ValueError("Duplicate graph run")
        result = graph.invoke({"data": initial}, config)
        pending = bool(result.get("__interrupt__"))
        db.execute("INSERT INTO graph_runs VALUES (?, ?, ?)", (run_id, pending, _snapshot(saver)))
    return result["data"]


def resume(run_id: str, decision: str) -> dict:
    """Called only after the service authorizes the analyst."""
    if decision not in ("approve", "reject"):
        raise ValueError("Expected approve or reject")
    with closing(_database()) as db, db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute(
            "SELECT snapshot FROM graph_runs WHERE run_id=? AND pending=1", (run_id,)
        ).fetchone()
        if not row:
            raise ValueError("No pending graph review")
        saver = _restore(row[0])
        graph = _build(saver, {}, {})
        config = {"configurable": {"thread_id": run_id}}
        result = graph.invoke(Command(resume=decision), config)
        if result.get("decision") != decision or result.get("__interrupt__"):
            raise RuntimeError("Review did not complete")
        db.execute(
            "UPDATE graph_runs SET pending=0, snapshot=? WHERE run_id=?",
            (_snapshot(saver), run_id),
        )
    return result["data"]


def completed_decision(run_id: str) -> str | None:
    """Reconcile a graph commit if the application stopped before acknowledging it."""
    with closing(_database()) as db:
        row = db.execute(
            "SELECT snapshot FROM graph_runs WHERE run_id=? AND pending=0", (run_id,)
        ).fetchone()
        if not row:
            return None
        checkpoint = _restore(row[0]).get({"configurable": {"thread_id": run_id}})
        return checkpoint["channel_values"].get("decision") if checkpoint else None
