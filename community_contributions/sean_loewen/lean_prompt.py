from datetime import date

plans = {plan["plan"]: plan for plan in load("plans.json")["plans"]}

ADVENTURE = "Adventure sports are bungee jumping, skydiving, paragliding, scuba below 10 meters, heli-skiing, roped mountaineering and white-water rafting above grade 3, with any required certification."
DEFINITIONS = "A family member is a spouse or partner, child, parent, sibling, grandparent or grandchild. A physician is a licensed doctor who is not the traveler, a companion or a family member. A traveling companion is a traveler named on the policy."
LEAN_INSTRUCTIONS = """Decide this UnderCover travel insurance claim from the wording below.
approve: covered and the required documents are attached; payout per Payment.
decline: not covered.
refer: a required document is missing, the story and documents disagree, or the wording does not settle it."""


class ShortDecision(BaseModel):
    rationale: str = Field(description="One sentence, citing the section")
    decision: Literal["approve", "decline", "refer"]
    payout: float = Field(description="USD; 0 unless approve")


def body(heading):
    return sections[heading].split("\n", 1)[1].strip()


def money(amount):
    return f"${amount:,.2f}".removesuffix(".00")


def days_between(first, second):
    return (date.fromisoformat(second) - date.fromisoformat(first)).days


def plan_limits(claim):
    """This plan's limits for this claim's benefit, looked up in code."""
    policy = policies[claim["policy_id"]]
    plan = plans[policy["plan"]]
    kind = claim["claim_type"]
    if kind in ("trip_cancellation", "trip_interruption"):
        lines = [f"Maximum: {money(plan['trip_cancellation_max'])} or the trip cost, {money(policy['trip']['trip_cost'])}, whichever is lower"]
    elif kind in ("trip_delay", "baggage_delay"):
        lines = [f"Waiting period: {plan[kind + '_waiting_hours']} hours", f"Maximum: {money(plan[kind + '_max'])}"]
    elif kind == "baggage":
        lines = [f"Maximum: {money(plan['baggage_max'])}", f"Per-item limit: {money(plan['per_item_limit'])}"]
        if "electronics_plus" in policy["add_ons"]:
            lines.append("Per-item limit for phones, tablets, laptops, cameras and lenses, e-readers and smartwatches: $1,200 (Electronics Plus)")
    else:
        lines = [f"Maximum: {money(plan[kind + '_max'])}"]
    lines.append(f"Deductible: {money(plan['deductible'])}, once per claim" if kind in ("baggage", "emergency_medical") else "No deductible")
    return "\n".join(lines)


def date_facts(claim):
    """The date arithmetic, done in code."""
    policy = policies[claim["policy_id"]]
    trip = policy["trip"]
    incident = claim["incident_date"]
    if trip["departs_on"] <= incident <= trip["returns_on"]:
        when = "during the trip"
    elif incident < trip["departs_on"]:
        when = f"{days_between(incident, trip['departs_on'])} days before the trip"
    else:
        when = f"{days_between(trip['returns_on'], incident)} days after the trip"
    return (f"Policy bought {policy['purchased_on']}. Trip {trip['departs_on']} to {trip['returns_on']}. "
            f"Incident {incident}, {when}, {days_between(policy['purchased_on'], incident)} days after purchase. "
            f"Filed {days_between(incident, claim['submitted_on'])} days after the incident (limit 90).")


def lean_messages(claim):
    """The lean prompt: only what this claim needs, with the document text."""
    policy = policies[claim["policy_id"]]
    kind = claim["claim_type"]
    wording = [f"## {BENEFITS[kind]}", body(BENEFITS[kind])]
    if kind == "emergency_medical":
        wording.append(ADVENTURE + (" The policy has the Adventure Sports add-on." if "adventure_sports" in policy["add_ons"] else " The policy has no Adventure Sports add-on."))
        if "pre_existing_waiver" in policy["add_ons"]:
            wording.append("The policy has the Pre-Existing Condition Waiver, which removes the pre-existing condition exclusion.")
    wording += ["## This plan", plan_limits(claim), "## Never covered", body("Never covered"), "## Payment", body("Payment")]
    if kind in ("trip_cancellation", "trip_interruption", "emergency_medical"):
        wording.append(DEFINITIONS)
    items = "\n".join(f"{n}. {i['description']} ({i['category']}): {money(i['amount'])}" for n, i in enumerate(claim["items"], 1))
    documents = "\n".join(f"- {d['name']}: {d['content']}" for d in claim["documents"])
    user = (f"Travelers: {', '.join(policy['travelers'])}. Destination: {policy['trip']['destination']}.\n{date_facts(claim)}\n\n"
            f"{claim['story']}\n\nItems:\n{items}\nTotal: {money(claim['amount_claimed'])}\n\nDocuments:\n{documents}")
    return [{"role": "system", "content": LEAN_INSTRUCTIONS + "\n\n" + "\n".join(wording)}, {"role": "user", "content": user}]


def decide_lean(claim, model, effort):
    """Like decide, but with the lean prompt, and it counts output tokens too."""
    start = time.time()
    response = openrouter.chat.completions.parse(
        model=model,
        messages=lean_messages(claim),
        response_format=ShortDecision,
        reasoning_effort=effort,
        extra_body={"provider": {"require_parameters": True}},
    )
    answer = response.choices[0].message.parsed
    return {
        "model": f"{model} (lean)",
        "effort": effort,
        "where": "OpenRouter",
        "claim_id": claim["claim_id"],
        "decision": answer.decision,
        "payout": answer.payout,
        "rationale": answer.rationale,
        "provider": response.provider,
        "input_tokens": response.usage.prompt_tokens,
        "output_tokens": response.usage.completion_tokens,
        "cost": response.usage.cost,
        "seconds": round(time.time() - start, 1),
    }


def run_lean(model, effort, claims, labels):
    """Like run, but with the lean prompt; also prints the tokens a claim."""
    results = []
    for claim in tqdm(claims, desc=f"{model} (lean)"):
        results.append(score(decide_lean(claim, model, effort), labels[claim["claim_id"]]))
    report(results)
    count = len(results)
    print(f"Tokens a claim: {sum(r['input_tokens'] for r in results) / count:,.0f} in, {sum(r['output_tokens'] for r in results) / count:,.0f} out")
    return results
