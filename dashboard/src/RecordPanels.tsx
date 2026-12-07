import { useCallback } from "react";
import { fetchClaimHistory, fetchPolicy } from "./api";
import { date, dollars, humanize } from "./format";
import { useApi } from "./useApi";

export function PolicyPanel({ policyId }: Readonly<{ policyId: string }>) {
  const load = useCallback(() => fetchPolicy(policyId), [policyId]);
  const { data: policy } = useApi(load, null);

  return (
    <section className="panel" aria-labelledby="the-policy">
      <h2 id="the-policy">
        Policy <span className="mono">{policyId}</span>
      </h2>
      {policy && (
        <dl className="facts">
          <dt>Plan</dt>
          <dd>{humanize(policy.plan)}</dd>
          <dt>Add-ons</dt>
          <dd>
            {policy.add_ons.length
              ? policy.add_ons.map(humanize).join(", ")
              : "None"}
          </dd>
          <dt>Trip</dt>
          <dd>
            {policy.trip.destination}, {date(policy.trip.departs_on)} to{" "}
            {date(policy.trip.returns_on)}
          </dd>
          <dt>Trip cost</dt>
          <dd className="mono">{dollars(policy.trip.trip_cost)}</dd>
          <dt>Travelers</dt>
          <dd>{policy.travelers.join(", ")}</dd>
          <dt>Bought</dt>
          <dd>
            {date(policy.purchased_on)}, through {policy.sold_through}
          </dd>
        </dl>
      )}
    </section>
  );
}

export function HistoryPanel({ customerId }: Readonly<{ customerId: string }>) {
  const load = useCallback(() => fetchClaimHistory(customerId), [customerId]);
  const { data: history } = useApi(load, null);

  return (
    <section className="panel" aria-labelledby="the-history">
      <h2 id="the-history">Claim history</h2>
      {history && (
        <>
          <p>
            {history.name}, a customer since {date(history.customer_since)}
          </p>
          {history.previous_claims.length ? (
            <ul className="history">
              {history.previous_claims.map((earlier) => (
                <li key={earlier.claim_id}>
                  <span className="mono">{earlier.claim_id}</span>{" "}
                  {humanize(earlier.claim_type)}, {date(earlier.incident_date)}:{" "}
                  {humanize(earlier.outcome)}, paid{" "}
                  <span className="mono">{dollars(earlier.amount_paid)}</span>
                  <br />
                  <span className="muted">{earlier.summary}</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted">No earlier claims.</p>
          )}
        </>
      )}
    </section>
  );
}
