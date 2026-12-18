from time import monotonic
import os
from sqlalchemy import select
from app import database as d, agents, knowledge, metrics, telemetry
from app.config import MODE
from app.runtime import RuntimeFactory
from app.schemas import Framework

SYSTEM = {"username": "coordinator", "role": "system"}


class Problem(Exception):
    def __init__(self, status, message):
        self.status = status
        self.message = message


def require(db, model, key):
    obj = db.get(model, key)
    if not obj:
        raise Problem(404, "Record not found")
    return obj


def start(case_id, framework, actor, correlation, comparison=None, shared=None):
    with d.write() as db:
        case = require(db, d.FraudDisputeCase, case_id)
        if not comparison and case.status not in {"submitted", "investigation_failed"}:
            raise Problem(409, "Case already under investigation or reviewed")
        snapshot = shared or d.snapshot(db, case.data)
        run_id = d.uid("RUN")
        if not comparison:
            case.current = run_id
            case.status = "investigating"
        data = dict(
            run_id=run_id,
            case_id=case_id,
            framework=str(framework),
            llm_mode=MODE,
            started_by=actor["username"],
            correlation_id=correlation,
            started_at=d.now(),
            snapshot_hash=d.digest(snapshot),
            elapsed_ms=None,
            tool_count=0,
            llm_count=0,
            tokens=None,
            result=None,
            trace=[],
        )
        db.add(
            d.InvestigationRun(
                id=run_id, case_id=case_id, status="investigating", comparison=comparison, data=data
            )
        )
        d.audit(db, "investigation_started", actor, case_id, data)
        return data, snapshot


def execute(data, snapshot, factory=RuntimeFactory, revision=None):
    begin = monotonic()
    trace = []

    def log(action, **kw):
        trace.append(dict(action=action, timestamp=d.now(), **kw))
        with d.write() as db:
            d.audit(db, action, SYSTEM, data["case_id"], data, **kw)

    pipeline = agents.Pipeline(snapshot, log)
    state = None
    try:
        version = knowledge.version()
        if revision and revision != version:
            raise ValueError("Policy version changed")
        data["policy_version"] = version
        data["embedding_model"] = (
            os.getenv("GEMINI_EMBEDDING_MODEL") if MODE == "live" else "hash-4096-v2"
        )
        initial = {k: data[k] for k in ("case_id", "run_id", "framework", "llm_mode")}
        initial["case"] = snapshot["case"]
        state = factory.create(data).start_investigation(initial, pipeline)
        result = pipeline.validate(state)
        if knowledge.version() != version:
            raise ValueError("Policy changed")
        data.update(result=result, tokens=state["intake_result"]["tokens"])
        log("recommendation_generated", ids=result["evidence_ids"])
        status = "pending_human_review"
    except Exception as error:
        status = "investigation_failed"
        data.update(result=None, error=type(error).__name__, retryable=True)
        state = None
    data.update(
        trace=trace,
        elapsed_ms=round((monotonic() - begin) * 1000, 3),
        tool_count=pipeline.count,
        llm_count=pipeline.llm_count,
    )
    with d.write() as db:
        run = require(db, d.InvestigationRun, data["run_id"])
        if run.status != "investigating":
            return run.public()
        run.data = data
        run.status = status
        run.state = state
        if not run.comparison:
            case = require(db, d.FraudDisputeCase, run.case_id)
            if case.current != run.id:
                raise Problem(409, "Stale investigation")
            case.status = status
        if state:
            db.add(d.InvestigationRecommendation(id=run.id, data=result))
            for model, field in [
                (d.PolicyCitation, "policy_citations"),
                (d.RiskIndicator, "observed_indicators"),
            ]:
                for i, row in enumerate(result[field]):
                    db.add(model(id=f"{run.id}:{i}", data=row))
        d.audit(
            db,
            status,
            SYSTEM,
            run.case_id,
            data,
            status="ok" if state else "failed",
            meta={"error": data.get("error")},
        )
        outcome = run.public()
    telemetry.export(outcome)
    return outcome


def review(case_id, body, actor, correlation):
    if actor["role"] != "analyst":
        raise Problem(403, "Analyst required")
    with d.write() as db:
        case = require(db, d.FraudDisputeCase, case_id)
        if case.status != "pending_human_review" or case.current != body.investigation_run_id:
            raise Problem(409, "Not the current pending investigation")
        run = require(db, d.InvestigationRun, case.current)
        if (
            run.status != case.status
            or run.comparison
            or run.case_id != case.id
            or not run.data["result"]
        ):
            raise Problem(409, "Run is not actionable")
        record = dict(
            **body.model_dump(), reviewer_id=actor["username"], timestamp=d.now(), case_id=case.id
        )
        db.add(d.AnalystReview(id=run.id, case_id=case.id, data=record))
        db.flush()
        case.reviewer = actor["username"]
        case.status = run.status = (
            "routing_approved" if body.decision == "approve" else "routing_rejected"
        )
        run.data = {**run.data, "continuation_status": "pending"}
        d.audit(db, case.status, actor, case.id, run.data, correlation=correlation)
    return {**record, "continuation_status": complete(body.investigation_run_id)}


def complete(run_id):
    # Only persisted, authorized decisions enter the continuation path.
    with d.write() as db:
        run = require(db, d.InvestigationRun, run_id)
        decision = require(db, d.AnalystReview, run_id)
        if run.state.get("decision") or run.comparison:
            return
        try:
            final = RuntimeFactory.create(run.public()).resume_after_review(decision.data)
        except Exception:
            d.audit(db, "continuation_failed", SYSTEM, run.case_id, run.data, status="failed")
            run.data = {**run.data, "continuation_status": "retry_pending"}
            return "retry_pending"
        run.state = {**run.state, "decision": final["decision"]}
        run.data = {**run.data, "continuation_status": "completed"}
        d.audit(db, "investigation_resumed", SYSTEM, run.case_id, run.data)
        return "completed"


def recover():
    with d.write() as db:
        for run in db.scalars(select(d.InvestigationRun).filter_by(status="investigating")):
            run.status = "investigation_failed"
            run.data = {**run.data, "error": "Interrupted", "retryable": True}
            case = db.get(d.FraudDisputeCase, run.case_id)
            if case.current == run.id:
                case.status = run.status
            d.audit(db, run.status, SYSTEM, run.case_id, run.data, status="interrupted")
        ids = list(db.scalars(select(d.AnalystReview.id)))
    for run_id in ids:
        complete(run_id)


def compare(case_id, actor, correlation):
    with d.Session(d.engine) as db:
        snap = d.snapshot(db, require(db, d.FraudDisputeCase, case_id).data)
    comparison = d.uid("CMP")
    version = knowledge.version()
    runs = [
        execute(*start(case_id, f, actor, correlation, comparison, snap), revision=version)
        for f in Framework
    ]
    result = dict(comparison_id=comparison, runs=runs, agreement=metrics.compare(runs))
    with d.write() as db:
        db.add(d.Comparison(id=comparison, data=result))
    return result
