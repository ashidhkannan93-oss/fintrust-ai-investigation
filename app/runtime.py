from abc import ABC, abstractmethod
from app import adk, graph
from app.schemas import Framework


class InvestigationRuntime(ABC):
    def __init__(self, run):
        self.run = run

    @abstractmethod
    def start_investigation(self, initial, pipeline): ...

    @abstractmethod
    def resume_after_review(self, review): ...

    def get_investigation_status(self):
        return self.run["status"]

    def get_investigation_result(self):
        return self.run["result"]

    def get_execution_trace(self):
        return self.run["trace"]


class LangGraphInvestigationRuntime(InvestigationRuntime):
    def start_investigation(self, initial, pipeline):
        return graph.execute(self.run["run_id"], initial, pipeline.stages, pipeline.tools)

    def resume_after_review(self, review):
        run_id = self.run["run_id"]
        committed = graph.completed_decision(run_id)
        if committed:
            if committed != review["decision"]:
                raise ValueError("Checkpoint conflicts with persisted decision")
            return {"decision": committed}
        return graph.resume(run_id, review["decision"])


class GoogleADKInvestigationRuntime(InvestigationRuntime):
    def start_investigation(self, initial, pipeline):
        return adk.execute(self.run["run_id"], initial, pipeline.stages, pipeline.tools)

    def resume_after_review(self, review):
        # The ADK runner terminates at the gate; no more AI tasks after review.
        return {"decision": review["decision"], "reviewer_id": review["reviewer_id"]}


class RuntimeFactory:
    @staticmethod
    def create(run):
        runtime = {
            Framework.graph: LangGraphInvestigationRuntime,
            Framework.adk: GoogleADKInvestigationRuntime,
        }
        return runtime[Framework(run["framework"])](run)
