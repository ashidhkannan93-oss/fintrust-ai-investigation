import hashlib
import json
import os
from contextlib import contextmanager
from datetime import UTC, datetime
from uuid import uuid4

from sqlalchemy import JSON, Integer, String, ForeignKey, create_engine, select, text
from sqlalchemy.orm import DeclarativeBase, Session, mapped_column
from app.config import DATABASE, MODE

engine = create_engine(DATABASE, connect_args={"timeout": 10, "check_same_thread": False})


def now():
    return datetime.now(UTC).isoformat()


def uid(prefix):
    return prefix + "-" + uuid4().hex.upper()


def digest(value):
    return hashlib.sha256(
        json.dumps(value, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()


class Base(DeclarativeBase):
    pass


class Data(Base):
    __abstract__ = True
    id = mapped_column(String, primary_key=True)
    data = mapped_column(JSON, nullable=False)


class User(Base):
    __tablename__ = "users"
    username = mapped_column(String, primary_key=True)
    password_hash = mapped_column(String, nullable=False)
    role = mapped_column(String, nullable=False)
    customer_id = mapped_column(String)

    def public(self):
        return dict(username=self.username, role=self.role, customer_id=self.customer_id)


class Customer(Data):
    __tablename__ = "customers"


class Transaction(Data):
    __tablename__ = "transactions"


class DeviceEvidence(Data):
    __tablename__ = "devices"


class AuthenticationEvent(Data):
    __tablename__ = "authentication_events"


class CustomerDisputeHistory(Data):
    __tablename__ = "dispute_history"


class CustomerConfirmation(Data):
    __tablename__ = "customer_confirmations"


class PolicyDocument(Data):
    __tablename__ = "policies"


class FraudDisputeCase(Data):
    __tablename__ = "cases"
    status = mapped_column(String, nullable=False, default="submitted")
    owner = mapped_column(ForeignKey("customers.id"), nullable=False)
    current = mapped_column(String)
    reviewer = mapped_column(String)
    created = mapped_column(String, default=now)
    updated = mapped_column(String, default=now, onupdate=now)

    def public(self):
        return {
            **self.data,
            "case_status": self.status,
            "current_run_id": self.current,
            "reviewer_id": self.reviewer,
            "created_at": self.created,
            "updated_at": self.updated,
        }


class InvestigationRun(Data):
    __tablename__ = "runs"
    case_id = mapped_column(ForeignKey("cases.id"), nullable=False)
    status = mapped_column(String, nullable=False)
    comparison = mapped_column(String)
    state = mapped_column(JSON)

    def public(self):
        return {**self.data, "status": self.status, "comparison_id": self.comparison}


class RiskIndicator(Data):
    __tablename__ = "indicators"


class PolicyCitation(Data):
    __tablename__ = "citations"


class InvestigationRecommendation(Data):
    __tablename__ = "recommendations"


class AnalystReview(Data):
    __tablename__ = "reviews"
    case_id = mapped_column(ForeignKey("cases.id"), nullable=False, unique=True)


class Comparison(Data):
    __tablename__ = "comparisons"


class AuditEvent(Base):
    __tablename__ = "audit"
    sequence = mapped_column(Integer, primary_key=True)
    case_id = mapped_column(String)
    data = mapped_column(JSON, nullable=False)


@contextmanager
def write():
    with Session(engine) as db, db.begin():
        db.execute(text("BEGIN IMMEDIATE"))
        yield db


def initialize():
    Base.metadata.create_all(engine)
    with write() as db:
        for operation in ("UPDATE", "DELETE"):
            db.execute(
                text(f"""CREATE TRIGGER IF NOT EXISTS prevent_{operation}
                BEFORE {operation} ON audit BEGIN SELECT RAISE(ABORT,'append only'); END""")
            )
        db.execute(
            text("""CREATE TRIGGER IF NOT EXISTS review_guard BEFORE INSERT ON reviews
            WHEN NOT EXISTS (SELECT 1 FROM cases c JOIN runs r ON c.current=r.id
                JOIN users u ON u.username=json_extract(NEW.data,'$.reviewer_id')
                WHERE c.id=NEW.case_id AND r.case_id=c.id AND r.id=NEW.id
                AND r.comparison IS NULL AND u.role='analyst'
                AND r.status='pending_human_review' AND c.status=r.status
                AND length(trim(json_extract(NEW.data,'$.rationale')))>=10
                AND json_extract(NEW.data,'$.decision') IN ('approve','reject'))
            BEGIN SELECT RAISE(ABORT,'invalid review'); END""")
        )
        db.execute(
            text("""CREATE TRIGGER IF NOT EXISTS case_guard BEFORE UPDATE OF status ON cases
            WHEN NOT ((OLD.status IN ('submitted','investigation_failed') AND NEW.status='investigating')
            OR (OLD.status='investigating' AND NEW.status IN ('investigation_failed','pending_human_review'))
            OR (OLD.status='pending_human_review' AND EXISTS
              (SELECT 1 FROM reviews WHERE id=OLD.current AND case_id=OLD.id
                AND json_extract(data,'$.reviewer_id')=NEW.reviewer
                AND NEW.status=CASE json_extract(data,'$.decision')
                    WHEN 'approve' THEN 'routing_approved' ELSE 'routing_rejected' END)))
            BEGIN SELECT RAISE(ABORT,'invalid transition'); END""")
        )


def audit(
    db,
    action,
    actor,
    case_id=None,
    run=None,
    status="ok",
    meta=None,
    correlation=None,
    ids=None,
    citations=None,
):
    last = db.scalar(select(AuditEvent).order_by(AuditEvent.sequence.desc()).limit(1))
    run = run or {}
    event = dict(
        audit_event_id=uid("AUD"),
        case_id=case_id,
        investigation_run_id=run.get("run_id"),
        timestamp=now(),
        correlation_id=correlation or run.get("correlation_id") or uid("REQ"),
        actor_id=actor["username"],
        actor_type="system" if actor["role"] == "system" else "user",
        actor_role=actor["role"],
        framework=run.get("framework"),
        action=action,
        event_status=status,
        source_evidence_ids=ids or [],
        policy_citation_ids=citations or [],
        model_identifier="mock" if MODE == "mock" else os.getenv("GEMINI_MODEL"),
        prompt_template_version="1",
        previous_event_hash=last.data["event_hash"] if last else "0" * 64,
        sanitized_metadata=meta or {},
    )
    event["event_hash"] = digest(event)
    db.add(AuditEvent(case_id=case_id, data=event))


def verify(db):
    previous = "0" * 64
    for item in db.scalars(select(AuditEvent).order_by(AuditEvent.sequence)):
        event = item.data.copy()
        if (
            item.case_id != event["case_id"]
            or event["previous_event_hash"] != previous
            or event.pop("event_hash") != digest(event)
        ):
            return False
        previous = digest(event)
    return True


def snapshot(db, case):
    def read(model, key):
        obj = db.get(model, key)
        return obj.data if obj else None

    tid = case["transaction_id"]
    txn = read(Transaction, tid)
    if not txn or txn["customer_id"] != case["customer_id"]:
        raise LookupError("Transaction unavailable")
    return dict(
        case=case,
        transaction=txn,
        device=read(DeviceEvidence, tid),
        authentication=read(AuthenticationEvent, tid),
        history=read(CustomerDisputeHistory, case["customer_id"]),
        confirmation=read(CustomerConfirmation, case["case_id"]),
    )


def create_case(db, fields, actor, correlation=None):
    snap = snapshot(db, fields)
    t = snap["transaction"] if not snap["transaction"].get("simulate_outage") else {}
    data = dict(
        **fields,
        amount=t.get("amount"),
        currency=t.get("currency"),
        transaction_channel=t.get("payment_channel"),
        merchant_or_beneficiary=t.get("merchant_or_beneficiary"),
        transaction_timestamp=t.get("timestamp"),
        transaction_status=t.get("transaction_status"),
        transaction_associated_location=t.get("transaction_location"),
        device_recognition_status=(snap["device"] or {}).get("recognition_status", "unknown"),
        authentication_status=(snap["authentication"] or {}).get(
            "authentication_status", "unavailable"
        ),
        prior_dispute_count=(snap["history"] or {}).get("prior_dispute_count"),
    )
    case = FraudDisputeCase(id=fields["case_id"], owner=fields["customer_id"], data=data)
    db.add(case)
    audit(db, "case_created", actor, case.id, correlation=correlation)
    db.flush()
    return case.public()
