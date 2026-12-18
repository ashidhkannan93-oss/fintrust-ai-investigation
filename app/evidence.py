"""Read-only evidence tools scoped to one independently authorized case."""

from copy import deepcopy
from time import sleep
from typing import Annotated

from pydantic import StringConstraints, validate_call

TransactionId = Annotated[str, StringConstraints(strict=True, pattern=r"^TXN-[0-9]{5}$")]
CustomerId = Annotated[str, StringConstraints(strict=True, pattern=r"^CUST-[0-9]{4}$")]
CaseId = Annotated[str, StringConstraints(strict=True, pattern=r"^BFS-FRD-[A-Z0-9]{4,32}$")]


class Evidence:
    def __init__(self, snapshot: dict):
        self._snapshot = deepcopy(snapshot)

    def _read(self, source: str, key: str, requested: str) -> dict:
        case = self._snapshot.get("case")
        row = self._snapshot.get(source)
        if (
            not isinstance(case, dict)
            or case.get(key) != requested
            or not isinstance(row, dict)
            or row.get(key) != requested
            or not isinstance(row.get("evidence_id"), str)
            or not row["evidence_id"].strip()
            or any(
                row[k] != case.get(k)
                for k in ("customer_id", "case_id", "transaction_id")
                if k in row
            )
        ):
            return {"error": f"{source} unavailable"}
        if source == "transaction" and row.get("simulate_outage"):
            raise TimeoutError
        return deepcopy(row)

    @validate_call
    def get_transaction_details(self, transaction_id: TransactionId) -> dict:
        """Read the disputed payment, retrying a timeout at most twice."""
        for delay in (0, 0.01, 0.02):
            if delay:
                sleep(delay)
            try:
                return self._read("transaction", "transaction_id", transaction_id)
            except TimeoutError:
                continue
        return {"error": "transaction unavailable after 3 attempts"}

    @validate_call
    def get_device_details(self, transaction_id: TransactionId) -> dict:
        """Read device recognition for the disputed payment."""
        return self._read("device", "transaction_id", transaction_id)

    @validate_call
    def get_authentication_evidence(self, transaction_id: TransactionId) -> dict:
        """Read authentication status for the disputed payment."""
        return self._read("authentication", "transaction_id", transaction_id)

    @validate_call
    def get_customer_dispute_history(self, customer_id: CustomerId) -> dict:
        """Read prior dispute count for the case owner."""
        return self._read("history", "customer_id", customer_id)

    @validate_call
    def get_customer_confirmations(self, case_id: CaseId) -> dict:
        """Read the separate, verified customer confirmation record."""
        return self._read("confirmation", "case_id", case_id)
