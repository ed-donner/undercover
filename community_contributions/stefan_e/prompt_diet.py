"""Prompt diet: find shorter prompts that keep the Week 1 Day 4 accuracy.

Runs the same 20 claims as labs/week1day4.ipynb through one OpenRouter model with
several prompt variants, and prints accuracy, input and output tokens, and cost
for each. Run from the repo root:

    .venv/bin/python community_contributions/stefan_e/prompt_diet.py
    .venv/bin/python community_contributions/stefan_e/prompt_diet.py --variants baseline,lean --repeats 2
"""

import argparse
import json
import os
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Literal

import pandas as pd
from dotenv import load_dotenv
from openai import ContentFilterFinishReasonError, LengthFinishReasonError, OpenAI
from pydantic import BaseModel, Field, ValidationError

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data"
load_dotenv(ROOT / ".env", override=True)
openrouter = OpenAI(base_url="https://openrouter.ai/api/v1", api_key=os.getenv("OPENROUTER_API_KEY"), timeout=120, max_retries=5)


def load(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


# --- The data, exactly as in the notebook ---------------------------------

def load_claims(held_out=False):
    """The 20 non-manual queue claims, or the 20 non-manual held-out claims, with their labels."""
    claims = load("evals/held_out_claims.json" if held_out else "claims.json")
    labels = {d["claim_id"]: d for d in load("evals/held_out_decisions.json" if held_out else "evals/decisions.json")}
    return [c for c in claims if labels[c["claim_id"]]["difficulty"] != "manual"], labels


claims, labels = load_claims()
policies = {p["policy_id"]: p for p in load("policies.json")}

short_wording = (DATA / "policy_wording_short.md").read_text(encoding="utf-8")
parts = short_wording.split("\n## ")
opening = parts[0]
sections = {part.split("\n")[0].strip(): "## " + part for part in parts[1:]}

BENEFITS = {
    "trip_cancellation": "Cancellation and Interruption",
    "trip_interruption": "Cancellation and Interruption",
    "trip_delay": "Trip Delay",
    "baggage_delay": "Baggage Delay",
    "baggage": "Baggage",
    "passport": "Passport",
    "emergency_medical": "Emergency Medical",
}


def make_wording(claim, keep_opening=True):
    headings = ["Limits", BENEFITS[claim["claim_type"]]]
    if policies[claim["policy_id"]]["add_ons"]:
        headings.append("Add-ons")
    headings += ["Never covered", "Payment", "Claims"]
    blocks = [opening.strip()] if keep_opening else []
    return "\n\n".join(blocks + [sections[h].strip() for h in headings])


def limits_for_plan(claim):
    """Only the Limits table column for this policy's plan, so the model can't read the wrong column."""
    plan = policies[claim["policy_id"]]["plan"].lower()
    rows = [line for line in sections["Limits"].strip().split("\n") if line.startswith("|")]
    if not rows or plan not in [cell.strip().lower() for cell in rows[0].strip("|").split("|")]:
        return sections["Limits"].strip()
    head = [cell.strip().lower() for cell in rows[0].strip("|").split("|")]
    col = head.index(plan)
    out = [f"## Limits ({plan} plan)", ""]
    for row in rows[2:]:
        cells = [cell.strip() for cell in row.strip("|").split("|")]
        out.append(f"- {cells[0]}: {cells[col]}")
    return "\n".join(out)


# --- Instructions ----------------------------------------------------------

INSTRUCTIONS = """You are a claims handler at UnderCover Travel Insurance.
Decide the claim you are given, using the policy wording below and the customer's policy record.

Choose one decision:
- approve: the wording covers the claim and the required documents are attached. Work out the payout using the Payment section.
- decline: the wording does not cover the claim.
- refer: a colleague needs to look at it, because a required document is missing, or the story and the documents disagree, or the wording does not settle the question.
"""

TERSE_INSTRUCTIONS = """Decide this travel insurance claim using the wording and policy record.
approve: covered and required documents attached; compute payout per Payment.
decline: not covered.
refer: required document missing, story and documents disagree, or wording unclear.
"""


# --- User prompts ------------------------------------------------------------

def record_and_details(claim):
    policy = policies[claim["policy_id"]]
    record = {k: v for k, v in policy.items() if k not in ["policy_id", "customer_id", "sold_through", "status"]}
    details = {k: v for k, v in claim.items() if k not in ["policy_id", "customer_id", "status"]}
    details["documents"] = [{"name": d["name"], "type": d["type"]} for d in claim["documents"]]
    return record, details


def user_baseline(claim):
    record, details = record_and_details(claim)
    return f"# Policy record\n\n{json.dumps(record)}\n\n# Claim\n\n{json.dumps(details)}\n"


def user_lean(claim):
    """Drop fields the decision can't depend on: the claim id and the one-line summary (the story says it all), and JSON whitespace."""
    record, details = record_and_details(claim)
    for key in ["claim_id", "summary"]:
        details.pop(key, None)
    compact = lambda obj: json.dumps(obj, separators=(",", ":"))
    return f"# Policy record\n{compact(record)}\n# Claim\n{compact(details)}\n"


def user_with_docs(claim, skip_types=()):
    """Like the baseline, but keep the text of the documents, except the types in skip_types.

    The baseline strips every document's text. Some claims turn on what a document says
    (or leaves out), e.g. a carrier certificate that gives no cause for the delay.
    """
    record, details = record_and_details(claim)
    details["documents"] = [
        {"name": d["name"], "type": d["type"]} | ({} if d["type"] in skip_types else {"content": d["content"]})
        for d in claim["documents"]
    ]
    return f"# Policy record\n\n{json.dumps(record)}\n\n# Claim\n\n{json.dumps(details)}\n"


# --- Output schemas ------------------------------------------------------------

class ClaimDecision(BaseModel):
    rationale: str = Field(description="2-3 sentences to explain the decision along with the relevant section of the policy")
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(description="The amount to pay in US dollars, or 0 for a decline or a referral")


class ShortDecision(BaseModel):
    rationale: str = Field(description="One short sentence naming the deciding rule")
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(description="USD to pay; 0 if decline or refer")


class BareDecision(BaseModel):
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(description="USD to pay; 0 if decline or refer")


# --- Variants: (system prompt builder, user prompt builder, schema) ------------

VARIANTS = {
    "baseline": (lambda c: f"{INSTRUCTIONS}\n{make_wording(c)}\n", user_baseline, ClaimDecision),
    "lean_json": (lambda c: f"{INSTRUCTIONS}\n{make_wording(c)}\n", user_lean, ClaimDecision),
    "terse_instr": (lambda c: f"{TERSE_INSTRUCTIONS}\n{make_wording(c, keep_opening=False)}\n", user_baseline, ClaimDecision),
    "plan_limits": (lambda c: f"{INSTRUCTIONS}\n{make_wording(c).replace(sections['Limits'].strip(), limits_for_plan(c))}\n", user_baseline, ClaimDecision),
    "short_why": (lambda c: f"{INSTRUCTIONS}\n{make_wording(c)}\n", user_baseline, ShortDecision),
    "no_why": (lambda c: f"{INSTRUCTIONS}\n{make_wording(c)}\n", user_baseline, BareDecision),
    "lean": (lambda c: f"{TERSE_INSTRUCTIONS}\n{make_wording(c, keep_opening=False).replace(sections['Limits'].strip(), limits_for_plan(c))}\n", user_lean, ShortDecision),
    # Spend tokens where they matter: the document text, with the cheap short_why output.
    "all_docs": (lambda c: f"{INSTRUCTIONS}\n{make_wording(c)}\n", user_with_docs, ShortDecision),
    "docs_no_receipts": (lambda c: f"{INSTRUCTIONS}\n{make_wording(c)}\n", lambda c: user_with_docs(c, skip_types=("receipt",)), ShortDecision),
}


def ask(model, effort, messages, schema):
    for attempt in range(1, 4):
        try:
            return openrouter.chat.completions.parse(
                model=model, messages=messages, response_format=schema, reasoning_effort=effort,
                extra_body={"provider": {"require_parameters": True}},
            )
        except (LengthFinishReasonError, ContentFilterFinishReasonError, ValidationError) as error:
            print(f"  {type(error).__name__} on try {attempt}, asking again")
    raise RuntimeError(f"No answer from {model} after 3 tries")


def decide(claim, variant, model, effort):
    system, user, schema = VARIANTS[variant]
    start = time.time()
    response = ask(model, effort, [{"role": "system", "content": system(claim)}, {"role": "user", "content": user(claim)}], schema)
    answer = response.choices[0].message.parsed
    label = labels[claim["claim_id"]]
    usage = response.usage
    return {
        "variant": variant,
        "claim_id": claim["claim_id"],
        "decision": answer.decision,
        "payout": answer.payout,
        "decision_right": answer.decision == label["decision"],
        "right": answer.decision == label["decision"] and abs(answer.payout - label["payout"]) <= 1,
        "input_tokens": usage.prompt_tokens,
        "output_tokens": usage.completion_tokens,
        "cost": getattr(usage, "cost", None) or 0.0,
        "seconds": round(time.time() - start, 1),
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="deepseek/deepseek-v4.1-flash")
    parser.add_argument("--effort", default="low")
    parser.add_argument("--variants", default=",".join(VARIANTS))
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--workers", type=int, default=8)
    parser.add_argument("--held-out", action="store_true", help="Score on the held-out claims the variants were not tuned on")
    args = parser.parse_args()

    global claims, labels
    claims, labels = load_claims(held_out=args.held_out)

    jobs = [(c, v) for _ in range(args.repeats) for v in args.variants.split(",") for c in claims]
    print(f"{len(jobs)} calls to {args.model} (effort {args.effort})")
    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(lambda job: decide(job[0], job[1], args.model, args.effort), jobs))

    df = pd.DataFrame(results)
    out = Path(__file__).with_name(f"prompt_diet_{args.model.split('/')[-1]}{'_held_out' if args.held_out else ''}.csv")
    df.to_csv(out, index=False)
    runs = args.repeats * len(claims)
    table = df.groupby("variant").agg(
        decisions_right=("decision_right", "sum"),
        with_payout=("right", "sum"),
        avg_input_tokens=("input_tokens", "mean"),
        avg_output_tokens=("output_tokens", "mean"),
        cost_per_claim=("cost", "mean"),
    )
    table["decisions_right"] = (table["decisions_right"] / args.repeats).round(1)
    table["with_payout"] = (table["with_payout"] / args.repeats).round(1)
    table = table.round({"avg_input_tokens": 0, "avg_output_tokens": 0, "cost_per_claim": 6})
    print(f"\nScores are out of {len(claims)}, averaged over {args.repeats} repeat(s)\n")
    print(table.sort_values(["decisions_right", "avg_input_tokens"], ascending=[False, True]).to_string())
    print(f"\nPer-claim results saved to {out.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
