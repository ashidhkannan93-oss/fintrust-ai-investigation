from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Framework(StrEnum):
    graph = "langgraph"
    adk = "google_adk"


Allegation = Literal["unauthorized", "duplicate", "suspicious", "unknown"]
CaseId = Annotated[str, StringConstraints(pattern=r"^BFS-FRD-[A-Z0-9]{4,32}$")]


class Login(Record):
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=256)


class Complaint(Record):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "transaction_id": "TXN-98765",
                    "allegation_type": "unauthorized",
                    "customer_reported_location": "Bengaluru",
                    "complaint_text": "I did not authorize this online card payment.",
                }
            ]
        }
    )
    transaction_id: str = Field(pattern=r"^TXN-[A-Za-z0-9-]{1,48}$")
    allegation_type: Allegation = "unknown"
    complaint_text: str = Field(min_length=5, max_length=3000)
    customer_reported_location: str | None = Field(None, min_length=1, max_length=100)


class Start(Record):
    framework: Framework


class Review(Record):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "investigation_run_id": "RUN-EXAMPLE",
                    "decision": "approve",
                    "rationale": "Unrecognized device and unresolved authentication warrant specialist review.",
                }
            ]
        }
    )
    investigation_run_id: str = Field(min_length=1, max_length=80)
    decision: Literal["approve", "reject"]
    rationale: str = Field(min_length=10, max_length=1500)

    @field_validator("rationale")
    @classmethod
    def require_text(cls, value):
        if sum(c.isalnum() for c in value) < 5:
            raise ValueError("Explain the routing decision in words")
        return value


class Citation(Record):
    document_id: str
    document_title: str
    version: str
    section_id: str
    chunk_id: str
    source_reference: str
    quoted_passage: str


class Indicator(Record):
    indicator_code: str
    severity: Literal["medium", "high"]
    description: str
    evidence_ids: list[str] = Field(min_length=1)


class Payment(Record):
    transaction_id: str
    amount: Decimal = Field(gt=0, decimal_places=2, max_digits=18)
    currency: str = Field(pattern="^[A-Z]{3}$")
    channel: str


class InvestigationResult(Record):
    result_version: Literal["1.0"] = "1.0"
    case_id: CaseId
    investigation_run_id: str
    framework: Framework
    llm_mode: Literal["live", "mock"]
    allegation_type: Allegation
    complaint_summary: str
    investigation_summary: str | None = None
    unknown_fields: list[str] | None = None
    validation_flags: list[str] | None = None
    customer_allegations: list[str]
    injection_flags: list[str]
    transaction: Payment | None
    observed_facts: dict
    evidence_ids: list[str]
    observed_indicators: list[Indicator]
    missing_evidence: list[str]
    contradictions: list[str]
    policy_citations: list[Citation]
    policy_retrieval_status: Literal["retrieved", "abstained"]
    abstention_reason: str | None
    review_priority: Literal["low", "medium", "high", "insufficient_evidence"]
    recommended_route: Literal[
        "standard_review",
        "specialist_review",
        "duplicate_payment_review",
        "additional_evidence_required",
    ]
    recommendation_rationale: str
    human_review_required: Literal[True] = True
    case_status: Literal["pending_human_review"] = "pending_human_review"
