from functools import wraps
from pydantic import validate_call
from app import knowledge
from app.evidence import Evidence
from app.schemas import InvestigationResult, Allegation


@validate_call
def retrieve_banking_policy(query: str, allegation_type: Allegation) -> dict:
    citations = knowledge.retrieve(query, allegation_type)
    return {
        "policy_citations": citations,
        "policy_retrieval_status": "retrieved" if citations else "abstained",
        "abstention_reason": None
        if citations
        else f"No applicable {allegation_type} policy; request policy review.",
    }


def intake(s, tools, on_generate=None):
    c = s["case"]
    result = knowledge.intake(c["complaint_text"], c["allegation_type"], on_generate)
    return {"intake_result": result}


def evidence(s, tools):
    c = s["case"]
    tx = {"transaction_id": c["transaction_id"]}
    facts = dict(
        transaction=tools["get_transaction_details"](**tx),
        device=tools["get_device_details"](**tx),
        authentication=tools["get_authentication_evidence"](**tx),
        confirmation=tools["get_customer_confirmations"](case_id=c["case_id"]),
    )
    missing = [v["error"] for v in facts.values() if "error" in v]
    return {"observed_facts": facts, "missing_evidence": missing}


def risk(s, tools):
    c = s["case"]
    facts = {
        **s["observed_facts"],
        "history": tools["get_customer_dispute_history"](customer_id=c["customer_id"]),
    }
    txn = facts["transaction"]
    device = facts["device"]
    auth = facts["authentication"]
    missing = list(s["missing_evidence"])
    indicators = []
    contradictions = []

    def add(code, description, source, severity="medium"):
        indicators.append(
            dict(
                indicator_code=code,
                description=description,
                severity=severity,
                evidence_ids=[source["evidence_id"]],
            )
        )

    if device.get("recognition_status") == "unrecognized":
        add("UNRECOGNIZED_DEVICE", "Device is not recognized.", device, "high")
    elif device.get("recognition_status") == "unknown":
        missing.append("Device recognition unknown")
    loc = c.get("customer_reported_location")
    if (
        loc
        and txn.get("transaction_location")
        and loc.casefold() != txn["transaction_location"].casefold()
    ):
        contradictions.append(
            "Reported and transaction locations differ; locations do not establish consent."
        )
        add("REPORTED_LOCATION_DISCREPANCY", contradictions[-1], txn)
    if txn.get("new_beneficiary"):
        add("NEW_BENEFICIARY", "Transfer uses a new beneficiary.", txn, "high")
    if txn.get("duplicate_ids"):
        add("DUPLICATE_CANDIDATE", "Matching payment candidate requires reconciliation.", txn)
    if auth.get("authentication_status") != "confirmed":
        missing.append("Confirmed authentication evidence")
        if "evidence_id" in auth:
            add("AUTHENTICATION_GAP", "Authentication confirmation is unresolved.", auth)
    if (
        facts["confirmation"].get("verified_confirmation_status") == "confirmed"
        and s["intake_result"]["allegation_type"] == "unauthorized"
    ):
        contradictions.append(
            "Verified confirmation conflicts with the unauthorized payment allegation."
        )
    if "error" in facts["history"]:
        missing.append(facts["history"]["error"])
    return dict(
        observed_facts=facts,
        observed_indicators=indicators,
        missing_evidence=missing,
        contradictions=contradictions,
        evidence_ids=[v["evidence_id"] for v in facts.values() if "evidence_id" in v],
    )


def policy(s, tools):
    category = s["intake_result"]["allegation_type"]
    query = (
        category
        + " payment investigation authentication device review "
        + " ".join(i["indicator_code"].lower().replace("_", " ") for i in s["observed_indicators"])
    )
    return tools["retrieve_banking_policy"](query=query, allegation_type=category)


def route(s):
    facts = s["observed_facts"]
    if (
        not s["policy_citations"]
        or "error" in facts["transaction"]
        or (
            not facts["device"].get("recognition_status")
            or facts["device"].get("recognition_status") == "unknown"
        )
        and facts["authentication"].get("authentication_status") != "confirmed"
    ):
        return (
            "insufficient_evidence",
            "additional_evidence_required",
            "Resolve policy or critical evidence gaps before further review.",
        )
    if (
        facts["transaction"].get("duplicate_ids")
        and s["intake_result"]["allegation_type"] == "duplicate"
    ):
        return (
            "medium",
            "duplicate_payment_review",
            "Reconcile the matching transaction references.",
        )
    if any(i["severity"] == "high" for i in s["observed_indicators"]):
        return (
            "high",
            "specialist_review",
            "Specialist review: " + " ".join(i["description"] for i in s["observed_indicators"]),
        )
    return (
        ("medium" if s["contradictions"] or s["missing_evidence"] else "low"),
        "standard_review",
        "Review the available records and resolve any discrepancies.",
    )


def report(s, tools):
    priority, destination, reason = route(s)
    t = s["observed_facts"]["transaction"]
    intake = s["intake_result"]
    fields = (
        "case_id",
        "framework",
        "llm_mode",
        "observed_facts",
        "observed_indicators",
        "missing_evidence",
        "contradictions",
        "evidence_ids",
        "policy_citations",
        "policy_retrieval_status",
        "abstention_reason",
    )
    result = InvestigationResult(
        **{k: s[k] for k in fields},
        investigation_run_id=s["run_id"],
        allegation_type=intake["allegation_type"],
        complaint_summary=intake["complaint_summary"],
        investigation_summary=f"{len(s['evidence_ids'])} evidence records, {len(s['observed_indicators'])} indicators and {len(s['missing_evidence'])} unresolved evidence items. Human review required.",
        unknown_fields=intake["unknown_fields"],
        validation_flags=intake["validation_flags"],
        customer_allegations=intake["extracted_facts"],
        injection_flags=intake["injection_flags"],
        transaction=None
        if "error" in t
        else dict(
            transaction_id=t["transaction_id"],
            amount=t["amount"],
            currency=t["currency"],
            channel=t["payment_channel"],
        ),
        review_priority=priority,
        recommended_route=destination,
        recommendation_rationale=reason,
    )
    return {"recommendation": result.model_dump(mode="json")}


class Pipeline:
    def __init__(self, snapshot, log):
        ev = Evidence(snapshot)
        self.log = log
        self.count = 0
        self.llm_count = 0
        self.references = set()
        self.passages = []
        self.tools = {
            fn.__name__: self.instrument(fn)
            for fn in (
                ev.get_transaction_details,
                ev.get_device_details,
                ev.get_authentication_evidence,
                ev.get_customer_dispute_history,
                ev.get_customer_confirmations,
                retrieve_banking_policy,
            )
        }
        self.stages = {
            fn.__name__: self.stage(fn) for fn in (intake, evidence, risk, policy, report)
        }

    def instrument(self, fn):
        @wraps(fn)
        def call(**args):
            self.count += 1
            self.log("tool_invocation", meta={"tool": fn.__name__})
            result = fn(**args)
            if "error" in result:
                self.log("evidence_unavailable", status="unavailable", meta={"tool": fn.__name__})
            elif "policy_citations" in result:
                self.passages = result["policy_citations"]
                self.log(
                    "policy_retrieval",
                    status=result["policy_retrieval_status"],
                    citations=[c["chunk_id"] for c in self.passages],
                )
            else:
                self.references.add(result["evidence_id"])
                self.log("evidence_retrieved", ids=[result["evidence_id"]])
            return result

        return call

    def stage(self, fn):
        def run(state, tools):
            meta = {"agent": fn.__name__}
            self.log("agent_started", meta=meta)

            def count_generation():
                self.llm_count += 1

            changes = fn(state, tools, count_generation) if fn is intake else fn(state, tools)
            self.log("agent_completed", meta=meta)
            return changes

        return run

    def validate(self, state):
        result = InvestigationResult.model_validate(state["recommendation"])
        if set(result.evidence_ids) != self.references or any(
            not set(i.evidence_ids) <= self.references for i in result.observed_indicators
        ):
            raise ValueError("Unsupported evidence")
        if [c.model_dump() for c in result.policy_citations] != self.passages:
            raise ValueError("Unsupported citation")
        if result.model_dump(mode="json") != report(state, {})["recommendation"]:
            raise ValueError("Inconsistent recommendation")
        self.log("citation_validation", citations=[c.chunk_id for c in result.policy_citations])
        return result.model_dump(mode="json")
