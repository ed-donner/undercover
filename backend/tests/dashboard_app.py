"""A test-only API with scripted background models for browser verification."""

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage

from agent.tests.smoke import paced
from agent.tests.stubs import StubModel, call, scripted
from backend.main import create_app

SCENARIOS = {
    "CLM-1010": ("1000.00", "approve"),
    "CLM-1011": ("1000.01", "approve"),
    "CLM-1012": ("0.00", "decline"),
    "CLM-1013": ("0.00", "refer"),
    "CLM-1016": ("1000.00", "approve"),
    "CLM-1017": ("0.00", "refer"),
}


def stub_model(claim_id: str) -> BaseChatModel:
    if claim_id == "CLM-1015":
        raise ValueError("Test-only missing model configuration")
    payout, outcome = SCENARIOS.get(claim_id, ("0.00", "refer"))
    result = scripted(payout, outcome)
    if claim_id == "CLM-1014":
        result = StubModel(
            messages=iter(
                [
                    call("get_claim", {}, 1),
                    AIMessage(content="Test model stopped without a decision."),
                ]
            )
        )
    result.messages = paced(result.messages)
    return result


app = create_app(model_factory=stub_model)
