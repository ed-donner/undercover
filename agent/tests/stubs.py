"""Scripted tool-using models for credential-free integration tests."""

from decimal import Decimal

from langchain_core.language_models.fake_chat_models import GenericFakeChatModel
from langchain_core.messages import AIMessage


class StubModel(GenericFakeChatModel):
    """Use scripted tool calls through the real LangChain agent loop."""

    def bind_tools(self, tools, **kwargs):
        return self


def call(name, args, index):
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": name,
                "args": args,
                "id": str(index),
            }
        ],
    )


def scripted(
    payout="420.00",
    outcome="approve",
    calculation="245 + 95 + 80 = 420.00",
    references=None,
    try_large_payment=False,
):
    steps = [
        ("get_claim", {}),
        ("get_policy", {"policy_id": "POL-2001"}),
        ("get_customer", {"customer_id": "CUS-3001"}),
        ("get_plans", {}),
        ("get_policy_wording", {}),
        (
            "record_decision",
            {
                "outcome": outcome,
                "payout": payout,
                "calculation": calculation,
                "explanation": (
                    "The policy wording supports this outcome. "
                    "The documented evidence determines the amount."
                ),
                "policy_references": references or [3, 10],
            },
        ),
    ]
    if outcome == "approve" and (Decimal(payout) <= 1000 or try_large_payment):
        steps.append(("pay_claim", {"amount": payout}))
    messages = [call(name, args, i) for i, (name, args) in enumerate(steps)]
    messages.append(AIMessage(content="Processing complete."))
    return StubModel(messages=iter(messages))
