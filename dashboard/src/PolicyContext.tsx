interface ClaimContext {
  policy: {
    plan: string;
    purchased_on: string;
    add_ons: string[];
    travelers: string[];
    trip: {
      destination: string;
      departs_on: string;
      returns_on: string;
      trip_cost: number;
    };
  };
  customer: {
    name: string;
    previous_claims: {
      claim_id: string;
      filed_on: string;
      summary: string;
      outcome: string;
      amount_paid: number;
    }[];
  };
}

const money = (amount: number) =>
  new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" }).format(
    amount,
  );

export function PolicyContext({
  selected,
}: Readonly<{ selected: ClaimContext }>) {
  return (
    <>
      <h3>Policy and trip</h3>
      <ul>
        <li>
          Customer: {selected.customer.name}
          <span>{selected.policy.travelers.join(", ")}</span>
        </li>
        <li>
          Trip: {selected.policy.trip.destination}
          <span>
            {selected.policy.trip.departs_on} to{" "}
            {selected.policy.trip.returns_on}
          </span>
        </li>
        <li>
          Plan: {selected.policy.plan}
          <span>Purchased {selected.policy.purchased_on}</span>
        </li>
        <li>
          Trip cost
          <span>{money(selected.policy.trip.trip_cost)}</span>
        </li>
        <li>
          Add-ons
          <span>{selected.policy.add_ons.join(", ") || "None"}</span>
        </li>
      </ul>
      <h3>Customer claim history</h3>
      {selected.customer.previous_claims.length ? (
        <ul>
          {selected.customer.previous_claims.map((previous) => (
            <li key={previous.claim_id}>
              {previous.claim_id} · {previous.summary}
              <span>
                {previous.outcome} · {money(previous.amount_paid)} ·{" "}
                {previous.filed_on}
              </span>
            </li>
          ))}
        </ul>
      ) : (
        <p>No previous claims.</p>
      )}
    </>
  );
}
